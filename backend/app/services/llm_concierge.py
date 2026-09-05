import json
import logging
import os
import re
from typing import List, Dict, Any, Optional, Set

try:
    from groq import Groq
    GROQ_AVAILABLE = True
except ImportError:
    GROQ_AVAILABLE = False
    Groq = None

logger = logging.getLogger("groq_concierge")
from ..models import (
    CartItem,
    ChatMessage,
    ChatResponse,
    DecisionSlip,
    Product,
    MerchantSettings,
    GuardrailStatus
)
from ..services.catalog_service import catalog_service, ID_ALIASES
from ..services.settings_service import settings_service
from ..core.guardrails import FinancialGuardrailEngine
from ..core.audit_ledger import audit_ledger
from ..config import settings

def extract_requested_discount_pct(message: str) -> Optional[float]:
    """
    Extracts any explicit discount percentage requested by the user from natural language.
    e.g. 'Give me a 50% discount on the bundle' -> 50.0
         'Can I get 30 percent off?' -> 30.0
         'How about 25%?' -> 25.0
    """
    # Pattern 1: e.g. "50%", "50 %", "50.5%", "50 percent", "50% off", "50% discount"
    m1 = re.search(r'(\d+(?:\.\d+)?)\s*(?:%|percent)', message, re.IGNORECASE)
    if m1:
        try:
            return max(0.0, min(100.0, float(m1.group(1))))
        except ValueError:
            pass

    # Pattern 2: e.g. "discount of 30", "discount: 25", "discount 40"
    m2 = re.search(r'discount\s*(?:of|:)?\s*(\d+(?:\.\d+)?)', message, re.IGNORECASE)
    if m2:
        try:
            return max(0.0, min(100.0, float(m2.group(1))))
        except ValueError:
            pass

    # Pattern 3: e.g. "give me 30 off", "take 20 off"
    m3 = re.search(r'(?:give|get|take|want)\s*(?:me\s*)?(\d+(?:\.\d+)?)\s*off', message, re.IGNORECASE)
    if m3:
        try:
            return max(0.0, min(100.0, float(m3.group(1))))
        except ValueError:
            pass

    return None

class SessionContext:
    def __init__(self, session_id: str):
        self.session_id = session_id
        self.user_intent: Optional[str] = None
        self.current_category: Optional[str] = None
        self.current_search_query: str = ""
        self.active_products: List[Product] = []
        self.selected_product: Optional[Product] = None
        self.active_bundle: List[Product] = []
        self.excluded_product_ids: List[str] = []
        self.last_discount_requested: Optional[float] = None
        self.last_decision_slip: Optional[DecisionSlip] = None
        self.last_payment_failed: bool = False
        self.last_payment_failure_reason: Optional[str] = None
        self.interaction_count: int = 0
        self.chat_history: List[Dict[str, str]] = []

    def reset_conversation(self):
        """Resets conversational memory without altering the shopping cart."""
        self.user_intent = None
        self.current_category = None
        self.current_search_query = ""
        self.active_products = []
        self.selected_product = None
        self.active_bundle = []
        self.excluded_product_ids = []
        self.last_discount_requested = None
        self.interaction_count = 0
        self.chat_history = []

class LLMConciergeService:
    """
    Autonomous AI Shopping Concierge & Commerce Agent.
    3-Layer Architecture:
      1. Intent Understanding & Conversational Memory (anaphora, multi-filters, dynamic greetings)
      2. Tool & Backend Execution (catalog search, comparisons, bundles, cart mutations)
      3. Deterministic Financial Guardrails (strict 15% cap, 30% margin floor, audit logging)
    """

    def __init__(self):
        self.api_key = settings.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY", "")
        self.model_name = settings.GEMINI_MODEL
        self.groq_api_key = settings.GROQ_API_KEY or os.getenv("GROQ_API_KEY", "")
        self.groq_model = settings.GROQ_MODEL or os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
        self.sessions: Dict[str, SessionContext] = {}
        self._groq_client: Optional[Any] = None
        self._init_groq()

    def reload_credentials(self):
        """Loads or reloads Groq credentials from environment / .env."""
        from dotenv import load_dotenv
        load_dotenv(override=True)
        self.groq_api_key = os.getenv("GROQ_API_KEY", settings.GROQ_API_KEY)
        self.groq_model = os.getenv("GROQ_MODEL", settings.GROQ_MODEL)
        self._init_groq()

    def _init_groq(self):
        key = (self.groq_api_key or "").strip()
        if GROQ_AVAILABLE and key and key != "your_groq_api_key_here" and not key.startswith("your_"):
            try:
                self._groq_client = Groq(api_key=key, timeout=4.0)
            except Exception as e:
                logger.warning(f"[LLMConcierge] Failed to initialize Groq client: {e}")
                self._groq_client = None
        else:
            self._groq_client = None

    def get_or_create_session(self, session_id: str) -> SessionContext:
        if session_id not in self.sessions:
            self.sessions[session_id] = SessionContext(session_id)
        return self.sessions[session_id]

    def record_payment_failure_state(self, session_id: str, reason: str):
        """Records an interrupted checkout or failed payment in session memory."""
        ctx = self.get_or_create_session(session_id)
        ctx.last_payment_failed = True
        ctx.last_payment_failure_reason = reason

    def record_payment_success_state(self, session_id: str):
        """Clears failure state upon confirmed successful payment."""
        ctx = self.get_or_create_session(session_id)
        ctx.last_payment_failed = False
        ctx.last_payment_failure_reason = None

    def generate_response(
        self,
        message: str,
        cart_items: List[CartItem],
        merchant_settings: MerchantSettings,
        session_id: str = "default_session",
        chat_history: Optional[List[ChatMessage]] = None
    ) -> ChatResponse:
        """
        Master dispatcher for AI Concierge:
          1. Executes authoritative deterministic business logic (catalog search,
             bundle building, discount calculations, FinancialGuardrailEngine, actions).
          2. If Groq is enabled and query is conversational, passes deterministic facts
             to Groq for natural, editorial-grade phrasing.
          3. On any Groq failure, timeout, or missing key, seamlessly falls back to
             the deterministic response.
        """
        ctx = self.get_or_create_session(session_id)

        # 1. Authoritative deterministic execution
        deterministic_resp = self._generate_deterministic_response(
            message=message,
            cart_items=cart_items,
            merchant_settings=merchant_settings,
            session_id=session_id,
            chat_history=chat_history
        )

        # 2. Check if Groq client is active
        # Skip Groq for exact slash commands or when Groq client is not initialized
        clean_msg = message.strip()
        if not self._groq_client or clean_msg.startswith("/"):
            ctx.chat_history.append({"role": "user", "content": message})
            ctx.chat_history.append({"role": "assistant", "content": deterministic_resp.reply})
            if len(ctx.chat_history) > 12:
                ctx.chat_history = ctx.chat_history[-12:]
            return deterministic_resp

        # 3. Enhance reply with Groq
        enhanced_resp = self._enhance_with_groq(
            message=message,
            deterministic_resp=deterministic_resp,
            cart_items=cart_items,
            merchant_settings=merchant_settings,
            ctx=ctx
        )

        ctx.chat_history.append({"role": "user", "content": message})
        ctx.chat_history.append({"role": "assistant", "content": enhanced_resp.reply})
        if len(ctx.chat_history) > 12:
            ctx.chat_history = ctx.chat_history[-12:]

        return enhanced_resp

    def _enhance_with_groq(
        self,
        message: str,
        deterministic_resp: ChatResponse,
        cart_items: List[CartItem],
        merchant_settings: MerchantSettings,
        ctx: SessionContext
    ) -> ChatResponse:
        """
        Enhances the conversational response using Groq while strictly preserving
        deterministic products, prices, actions, and financial guardrails.
        """
        try:
            # Build factual constraints from deterministic evaluation
            facts = [f"Deterministic Reply: {deterministic_resp.reply}"]
            if deterministic_resp.suggested_products:
                prods_desc = "; ".join(
                    f"{p.name} (₹{p.price:,.2f}, Category: {p.category})"
                    for p in deterministic_resp.suggested_products
                )
                facts.append(f"Catalog Products: {prods_desc}")

            if cart_items:
                cart_desc = ", ".join(
                    f"{i.product_name} x{i.quantity} (₹{i.unit_price * i.quantity:,.2f})"
                    for i in cart_items
                )
                cart_total = sum(i.unit_price * i.quantity for i in cart_items)
                facts.append(f"Current Cart (Total ₹{cart_total:,.2f}): {cart_desc}")

            if deterministic_resp.decision_slip:
                slip = deterministic_resp.decision_slip
                facts.append(
                    f"Financial Guardrail Slip: Requested {slip.requested_discount_pct:.0f}%, "
                    f"Approved {slip.approved_discount_pct:.0f}%, Final Total ₹{slip.final_total:,.2f}, "
                    f"Status: {slip.status}"
                )

            if deterministic_resp.action:
                facts.append(f"Store Action Triggered: {deterministic_resp.action.get('type')}")

            system_prompt = (
                "You are the RazorGrowth AI Concierge for Artisan & Tech Collective. "
                "You provide sophisticated, warm, concise, and helpful conversational responses "
                "for a premium technology and lifestyle store (inspired by Razorpay's minimalist product voice).\n\n"
                "CRITICAL COMMERCIAL RULES:\n"
                "1. All commercial business logic, catalog retrieval, pricing, and financial guardrails have ALREADY been executed deterministically.\n"
                "2. You must NEVER recalculate, invent, or change any prices (₹), quantities, discount percentages (%), totals, or margins.\n"
                "3. Preserve all factual details from the system facts (product names, exact prices with ₹, discount percentages, and final totals).\n"
                "4. Keep responses articulate, helpful, and concise (2-4 sentences max).\n"
                "5. Do NOT mention 'system facts', 'deterministic rules', 'guardrail engine', or internal mechanisms to the shopper.\n"
                "6. If no Store Action Triggered is listed in the system facts, you MUST NEVER state, claim, or imply that any item or bundle was added to, removed from, or modified in the cart."
            )

            # Build message history for conversational context
            messages = [{"role": "system", "content": system_prompt}]
            for turn in ctx.chat_history[-4:]:
                messages.append({"role": turn["role"], "content": turn["content"]})

            user_prompt = (
                f"Customer Query: \"{message}\"\n\n"
                f"System Evaluated Facts:\n" + "\n".join(f"- {f}" for f in facts) + "\n\n"
                "Synthesize a natural, helpful, and polished response to the customer reflecting these exact facts:"
            )
            messages.append({"role": "user", "content": user_prompt})

            completion = self._groq_client.chat.completions.create(
                model=self.groq_model,
                messages=messages,
                temperature=0.3,
                max_tokens=300,
            )

            groq_text = completion.choices[0].message.content
            if groq_text and groq_text.strip():
                # Safety Invariant Guard: If no cart action was triggered, Groq cannot claim an item or bundle was added/removed
                has_add_action = bool(deterministic_resp.action and deterministic_resp.action.get("type") in ["ADD_TO_CART", "ADD_BUNDLE"])
                groq_lower = groq_text.lower()
                claims_cart_add = any(phrase in groq_lower for phrase in [
                    "added to your cart", "added to the cart", "added the bundle", "added this bundle",
                    "added both", "put in your cart", "placed in your cart", "included in your cart"
                ])
                if not has_add_action and claims_cart_add:
                    logger.warning("[LLMConcierge] Groq claimed cart mutation without corresponding action. Falling back to deterministic response.")
                    return deterministic_resp

                return ChatResponse(
                    reply=groq_text.strip(),
                    action=deterministic_resp.action,
                    suggested_products=deterministic_resp.suggested_products,
                    decision_slip=deterministic_resp.decision_slip,
                    quick_actions=deterministic_resp.quick_actions
                )
        except Exception as e:
            logger.warning(f"[LLMConcierge] Groq enhancement failed or timed out: {e}. Falling back to deterministic response.")

        return deterministic_resp

    def _generate_deterministic_response(
        self,
        message: str,
        cart_items: List[CartItem],
        merchant_settings: MerchantSettings,
        session_id: str = "default_session",
        chat_history: Optional[List[ChatMessage]] = None
    ) -> ChatResponse:
        ctx = self.get_or_create_session(session_id)
        ctx.interaction_count += 1
        msg_clean = message.strip()
        msg_lower = msg_clean.lower()

        # Update cart total metadata
        cart_subtotal = sum(i.unit_price * i.quantity for i in cart_items)
        cart_count = sum(i.quantity for i in cart_items)

        # -------------------------------------------------------------
        # STEP 1: Conversational Reset ("Start over", "Clear conversation")
        # -------------------------------------------------------------
        reset_phrases = ["start over", "clear conversation", "forget what we discussed", "reset chat", "restart", "forget that", "clear this conversation"]
        if any(rp in msg_lower for rp in reset_phrases):
            ctx.reset_conversation()
            return ChatResponse(
                reply="I've reset our conversation context. Your cart is preserved. What would you like to explore next?",
                quick_actions=["Explore Workspace", "Explore Studio Audio", "Explore Coffee", "View My Cart"]
            )

        # -------------------------------------------------------------
        # STEP 2: Slash Commands (/help, /cart, /products, /clear, etc.)
        # -------------------------------------------------------------
        if msg_clean.startswith("/"):
            cmd = msg_clean.lower().split()[0]
            if cmd == "/help":
                return ChatResponse(
                    reply=(
                        "Here is what I can do for you as your autonomous shopping concierge:\n\n"
                        "• **Search & Discover**: Ask for keyboards, audio gear, or coffee machines with custom filters\n"
                        "• **Compare Products**: Say *'Compare these'* or *'Which one is cheaper?'*\n"
                        "• **Build & Modify Setups**: Say *'Build me a coffee setup under ₹25k'* or *'Remove the grinder'*\n"
                        "• **Cart Control**: Say *'Add that one'*, *'Remove beans'*, or *'What is my total?'*\n"
                        "• **Negotiate Discounts**: Request eligible bundle discounts (evaluated by our margin guardrails)\n"
                        "• **Checkout & Recovery**: Say *'Checkout'* or *'Retry payment'*"
                    ),
                    quick_actions=["Build a Setup", "Browse Keyboards", "Audio Equipment", "View Cart"]
                )
            elif cmd == "/cart":
                return self._handle_cart_questions("what's in my cart", cart_items, ctx, merchant_settings)
            elif cmd in ["/products", "/catalog", "/categories"]:
                return ChatResponse(
                    reply="We curate premium products across three core categories: **Workspace & Tech**, **Audio & Lifestyle**, and **Coffee & Kitchen**. What would you like to see?",
                    suggested_products=catalog_service.get_all_products()[:4],
                    quick_actions=["Workspace Gear", "Studio Audio", "Coffee Equipment"]
                )
            elif cmd == "/clear":
                ctx.reset_conversation()
                return ChatResponse(reply="Conversation context reset.", quick_actions=["Browse Catalog", "Build Setup"])
            elif cmd in ["/checkout", "/pay"]:
                return self._handle_checkout_intent(cart_items, ctx)
            elif cmd in ["/audit", "/ledger"]:
                return self._handle_audit_query(ctx)

        # -------------------------------------------------------------
        # STEP 3: Dynamic Contextual Greetings
        # -------------------------------------------------------------
        greetings = ["hi", "hello", "hey", "good morning", "good afternoon", "good evening", "greetings", "yo"]
        is_greeting = any(msg_lower == g or msg_lower.startswith(g + " ") or msg_lower.startswith(g + ",") or msg_lower.startswith(g + "!") for g in greetings)
        
        # Guard: If user said "hi, I need a keyboard", it's a search, not just a greeting
        has_search_after_greeting = any(w in msg_lower for w in ["keyboard", "audio", "coffee", "machine", "headphones", "cart", "discount", "setup", "bundle", "under"])

        if is_greeting and not has_search_after_greeting:
            if ctx.last_payment_failed:
                return ChatResponse(
                    reply="Welcome back. Looks like your last test-mode payment was interrupted. Your cart is completely safe and no charge was made. Would you like to retry or generate a secure recovery link?",
                    quick_actions=["Retry Payment", "Return to Cart", "Generate Recovery Link"]
                )
            if cart_count > 0:
                return ChatResponse(
                    reply=f"Welcome back! You currently have **{cart_count} item(s)** in your cart (₹{cart_subtotal:,.2f}). Want me to finish the setup or check for eligible volume discounts?",
                    quick_actions=["View My Cart", "Apply Best Discount", "Recommend Accessories", "Proceed to Checkout"]
                )
            if ctx.current_category:
                cat_name = ctx.current_category
                return ChatResponse(
                    reply=f"Welcome back. Still looking for gear in **{cat_name}**? I can compare the options we found earlier or help assemble a complete setup.",
                    suggested_products=ctx.active_products[:3] if ctx.active_products else [],
                    quick_actions=["Compare Options", "Show Cheaper", f"Build {cat_name.split()[0]} Setup", "Find a Deal"]
                )
            if ctx.active_bundle:
                return ChatResponse(
                    reply="Your custom setup is ready. Would you like me to optimize the bundle items or check for an eligible promotional discount?",
                    suggested_products=ctx.active_bundle[:3],
                    quick_actions=["Apply Best Discount", "Add Bundle to Cart", "Make Cheaper", "Checkout"]
                )
            # First visit
            return ChatResponse(
                reply="Welcome to Artisan & Tech Collective! Looking for something specific, or want me to build a custom setup for you?",
                quick_actions=["Build Coffee Setup", "Workspace Products", "Studio Audio Gear", "Find Me a Deal"]
            )

        # -------------------------------------------------------------
        # STEP 4: Small Talk & Out-of-Scope
        # -------------------------------------------------------------
        if any(msg_lower == st for st in ["how are you?", "how are you", "how are you doing"]):
            return ChatResponse(
                reply="I'm doing well, ready to help you find equipment, assemble setups, and apply merchant-safe discounts. What are you shopping for today?",
                quick_actions=["Workspace Gear", "Audio Equipment", "Coffee Setup"]
            )
        if msg_lower in ["thanks", "thank you", "thanks!", "thx", "appreciate it", "cool", "nice", "awesome", "great", "ok", "okay"]:
            return ChatResponse(
                reply="You're welcome! Let me know if you'd like to adjust any items, review your cart, or proceed to checkout.",
                quick_actions=["View Cart", "Proceed to Checkout", "Find a Deal"]
            )
        if any(p in msg_lower for p in ["who are you", "what can you do", "what is your name"]):
            return ChatResponse(
                reply="I'm the **RazorGrowth AI Shopping Concierge**. I help you explore curated equipment, build compatible bundles, negotiate merchant-backed volume discounts, and complete seamless Razorpay checkout.",
                quick_actions=["Build a Setup", "Browse Keyboards", "Audio Equipment", "View Cart"]
            )
        
        # Out of scope detection (e.g. general trivia, weather, etc.)
        out_of_scope_cues = ["capital of", "who is the president", "tell me a joke", "write a poem", "solve this equation", "weather in", "how old are you"]
        if any(cue in msg_lower for cue in out_of_scope_cues):
            return ChatResponse(
                reply="I’m specialized strictly in equipment curation, product setups, bundle savings, and checkout for Artisan & Tech Collective. If you're looking for a product, bundle, discount, or order help, I'm here to assist!",
                quick_actions=["Workspace Products", "Audio Gear", "Coffee Machines", "View Cart"]
            )

        # -------------------------------------------------------------
        # STEP 5: Payment Failure & Recovery Follow-Ups
        # -------------------------------------------------------------
        is_payment_recovery = any(w in msg_lower for w in ["retry", "try again", "pay again", "why did payment fail", "generate recovery link", "recovery link", "payment link", "failed payment", "go back to cart"])
        if is_payment_recovery:
            if any(w in msg_lower for w in ["why did payment fail", "why did it fail"]):
                reason = ctx.last_payment_failure_reason or "Test Mode Payment Failure"
                return ChatResponse(
                    reply=f"The last payment attempt could not be completed because: **{reason}**. Your cart was preserved, and no amount was charged. You can retry with another method or generate a permissioned payment link with a courtesy 5% discount.",
                    quick_actions=["Retry Payment", "Generate Recovery Link", "Return to Cart"]
                )
            if any(w in msg_lower for w in ["generate recovery link", "recovery link", "payment link"]):
                return ChatResponse(
                    reply="I've prepared a permissioned recovery link with an automatic courtesy discount.",
                    action={"type": "REQUEST_RECOVERY_LINK"},
                    quick_actions=["Open Recovery Modal", "Retry Payment", "Return to Cart"]
                )
            if any(w in msg_lower for w in ["retry", "try again", "pay again"]):
                return ChatResponse(
                    reply="Re-initiating secure checkout for your cart...",
                    action={"type": "RETRY_PAYMENT"},
                    quick_actions=["Return to Cart"]
                )
            if any(w in msg_lower for w in ["go back to cart", "return to cart", "back to cart"]):
                return ChatResponse(
                    reply="Opening your shopping cart drawer.",
                    action={"type": "OPEN_CART"}
                )

        # -------------------------------------------------------------
        # STEP 6: Audit Ledger & Policy Awareness Questions
        # -------------------------------------------------------------
        audit_phrases = ["audit", "ledger", "hash chain", "sha-256", "recorded", "verify transaction", "is the audit chain valid", "financial decision"]
        if any(ap in msg_lower for ap in audit_phrases) and not any(w in msg_lower for w in ["buy", "add", "keyboard", "coffee"]):
            return self._handle_audit_query(ctx)

        policy_phrases = ["discount limit", "margin floor", "maximum discount", "policy", "what happens above 25000", "what happens above ₹25", "approval threshold"]
        if any(pp in msg_lower for pp in policy_phrases) and not any(w in msg_lower for w in ["give me", "apply", "want", "take"]):
            return self._handle_policy_query(merchant_settings)

        # -------------------------------------------------------------
        # STEP 7: Bundle Modification & Building
        # -------------------------------------------------------------
        bundle_modify_cues = ["remove the grinder", "remove grinder", "add coffee beans", "add beans", "replace the machine", "cheaper grinder", "upgrade the keyboard", "add a desk mat", "remove everything except", "make this setup cheaper", "keep the machine"]
        if any(c in msg_lower for c in bundle_modify_cues):
            is_cart_removal = any(c in msg_lower for c in ["remove the grinder", "remove grinder"]) and any("grinder" in i.product_name.lower() for i in cart_items)
            if not is_cart_removal:
                return self._handle_bundle_modification(msg_clean, msg_lower, ctx, merchant_settings)

        bundle_build_cues = ["build me a", "build a setup", "create a setup", "build a bundle", "put together a setup", "home office setup", "coffee setup", "espresso setup", "workspace setup", "studio setup", "everything i need"]
        if any(c in msg_lower for c in bundle_build_cues):
            return self._handle_bundle_creation(msg_clean, msg_lower, ctx, merchant_settings)

        # -------------------------------------------------------------
        # STEP 8: Comparison Engine ("Compare these", "Which one is cheaper?", "What's the difference?")
        # -------------------------------------------------------------
        is_compare_intent = any(w in msg_lower for w in [
            "compare", "which is better", "which one is better", "which is cheaper", "which one is cheaper",
            "what's the difference", "what is the difference", "which one should i buy",
            "pros and cons", "versus", " vs "
        ])
        if is_compare_intent:
            return self._handle_product_comparison(msg_clean, msg_lower, ctx)

        # -------------------------------------------------------------
        # STEP 9: Cart Inquiries & Direct Cart Control
        # -------------------------------------------------------------
        cart_action_res = self._handle_cart_mutations(msg_clean, msg_lower, cart_items, ctx, merchant_settings)
        if cart_action_res:
            return cart_action_res

        cart_query_res = self._handle_cart_questions(msg_lower, cart_items, ctx, merchant_settings)
        if cart_query_res:
            return cart_query_res

        # -------------------------------------------------------------
        # STEP 10: Checkout & Payment Intent ("Checkout", "Buy this", "Buy it", "Proceed to payment")
        # -------------------------------------------------------------
        checkout_cues = ["checkout", "buy this", "buy it", "buy now", "proceed to payment", "pay now", "place order", "complete purchase"]
        if any(msg_lower == c or msg_lower.startswith(c + " ") or msg_lower.startswith(c + "!") for c in checkout_cues):
            return self._handle_checkout_intent(cart_items, ctx)

        # -------------------------------------------------------------
        # STEP 11: Discount Negotiation & Deterministic Guardrails
        # -------------------------------------------------------------
        extracted_discount = extract_requested_discount_pct(msg_clean)
        is_discount_intent = extracted_discount is not None or any(
            p in msg_lower for p in [
                "discount", "% off", "percent off", "deal on bundle", "coupon", "promo",
                "can you do better", "best price", "cheaper price", "make it cheaper",
                "lower the price", "best offer", "biggest discount", "why can't i get", "why not"
            ]
        )

        if is_discount_intent:
            return self._handle_discount_negotiation(msg_clean, msg_lower, extracted_discount, cart_items, ctx, merchant_settings)

        # -------------------------------------------------------------
        # STEP 12: General Recommendations ("What's the best keyboard?", "Recommend something")
        # -------------------------------------------------------------
        is_rec_intent = any(msg_lower == r or msg_lower.startswith(r + " ") for r in ["recommend something", "what would you pick", "what's the best", "what is the best", "what's the best value", "i don't know what i need"])
        if is_rec_intent:
            return self._handle_recommendations(msg_clean, msg_lower, ctx)

        # -------------------------------------------------------------
        # STEP 13: Product Discovery & Multi-Filter Query Retrieval
        # -------------------------------------------------------------
        return self._handle_product_search(msg_clean, msg_lower, ctx)

    # -----------------------------------------------------------------
    # SUB-HANDLERS
    # -----------------------------------------------------------------

    def _handle_cart_mutations(
        self,
        msg_clean: str,
        msg_lower: str,
        cart_items: List[CartItem],
        ctx: SessionContext,
        merchant_settings: MerchantSettings
    ) -> Optional[ChatResponse]:
        """Detects and executes in-chat cart actions: Add, Remove, Update, Clear."""
        # Clear Cart
        if any(w in msg_lower for w in ["clear my cart", "clear cart", "empty my cart", "empty the cart", "delete everything in my cart"]):
            return ChatResponse(
                reply="I've cleared your shopping cart. What would you like to explore next?",
                action={"type": "CLEAR_CART"},
                quick_actions=["Explore Workspace", "Explore Audio", "Explore Coffee"]
            )

        # Check bundle addition intent first
        is_bundle_add_intent = any(b in msg_lower for b in [
            "add this bundle", "add the bundle", "add bundle", "add my bundle",
            "include this bundle", "include bundle", "add this setup", "add the setup",
            "add setup", "add these items", "add all items", "add all to cart",
            "add both to cart", "add both items", "add whole bundle", "add entire bundle",
            "add complete bundle", "put this bundle", "put bundle"
        ]) or (
            "bundle" in msg_lower and any(w in msg_lower for w in ["add", "buy", "include", "put"]) and not any(r in msg_lower for r in ["remove", "delete", "drop", "discount", "%"])
        )

        if is_bundle_add_intent and not any(w in msg_lower for w in ["don't add", "dont add", "do not add"]):
            bundle_to_add = ctx.active_bundle if ctx.active_bundle else (ctx.active_products if len(ctx.active_products) >= 2 else [])
            if not bundle_to_add:
                return ChatResponse(
                    reply="You don't currently have an active bundle or setup selected. Would you like me to build a custom setup for Coffee, Workspace, or Studio Audio?",
                    quick_actions=["Build Coffee Setup", "Build Workspace Setup", "Build Audio Setup"]
                )

            bundle_pids = [p.id for p in bundle_to_add]
            subtotal = sum(p.price for p in bundle_to_add)
            cart_dto = [
                CartItem(product_id=p.id, product_name=p.name, unit_price=p.price, unit_cost=p.cost_price, quantity=1)
                for p in bundle_to_add
            ]
            slip = FinancialGuardrailEngine.evaluate_discount(
                cart_items=cart_dto,
                requested_discount_pct=12.0,
                action="ADD_BUNDLE_EVALUATION",
                settings=merchant_settings
            )
            ctx.last_decision_slip = slip

            items_list = ", ".join(f"**{p.name}**" for p in bundle_to_add)
            reply = (
                f"Added the complete bundle ({len(bundle_to_add)} items: {items_list}) to your cart. "
                f"Subtotal: ₹{subtotal:,.2f} with an eligible **{slip.approved_discount_pct:.0f}% bundle discount** "
                f"(Final: ₹{slip.final_total:,.2f})."
            )
            return ChatResponse(
                reply=reply,
                action={
                    "type": "ADD_BUNDLE",
                    "product_ids": bundle_pids,
                    "discount_pct": slip.approved_discount_pct
                },
                suggested_products=bundle_to_add,
                decision_slip=slip,
                quick_actions=["View Cart", "Proceed to Checkout", "Explore Accessories"]
            )

        # Add to cart
        is_add_intent = any(w in msg_lower for w in ["add ", "add that", "add it", "add to cart", "buy that", "include that", "put in cart", "add both"])
        if is_add_intent and not any(w in msg_lower for w in ["don't add", "dont add", "do not add"]):
            # Quantity extraction
            qty = 1
            qty_match = re.search(r'\b(?:add|make it|quantity|qty)\s*(?:of\s*)?(\d+)\b', msg_lower)
            if qty_match:
                qty = int(qty_match.group(1))
            elif "two" in msg_lower:
                qty = 2
            elif "three" in msg_lower:
                qty = 3

            # Resolving product candidate
            target_prod = None

            if "both" in msg_lower and len(ctx.active_products) >= 2:
                p1, p2 = ctx.active_products[0], ctx.active_products[1]
                return ChatResponse(
                    reply=f"Added both the **{p1.name}** (₹{p1.price:,.2f}) and **{p2.name}** (₹{p2.price:,.2f}) to your cart.",
                    action={"type": "ADD_BUNDLE", "product_ids": [p1.id, p2.id]},
                    suggested_products=[p1, p2],
                    quick_actions=["View Cart", "Apply Bundle Discount", "Proceed to Checkout"]
                )

            # Check pronouns / anaphora
            if any(w in msg_lower for w in ["that one", "add that", "add it", "the cheaper one", "the first one", "that"]):
                if "cheaper" in msg_lower and ctx.active_products:
                    target_prod = min(ctx.active_products, key=lambda x: x.price)
                elif "first" in msg_lower and ctx.active_products:
                    target_prod = ctx.active_products[0]
                elif ctx.selected_product:
                    target_prod = ctx.selected_product
                elif len(ctx.active_products) == 1:
                    target_prod = ctx.active_products[0]
                elif len(ctx.active_products) > 1:
                    p1 = ctx.active_products[0]
                    p2 = ctx.active_products[1]
                    return ChatResponse(
                        reply=f"Which one would you like to add — the **{p1.name}** (₹{p1.price:,.2f}) or the **{p2.name}** (₹{p2.price:,.2f})?",
                        quick_actions=[f"Add {p1.name}", f"Add {p2.name}", "Add Both"]
                    )

            # Name or tag match with strict precedence: full name match > alias > best tag match
            if not target_prod:
                # 1. Exact full name match
                for p in catalog_service.get_all_products():
                    if p.name.lower() in msg_lower:
                        target_prod = p
                        break

            if not target_prod:
                # 2. Canonical common aliases
                alias_map = {
                    "keyboard": "prod_mech_keyboard",
                    "mechanical keyboard": "prod_mech_keyboard",
                    "aero 75": "prod_mech_keyboard",
                    "desk mat": "prod_desk_mat",
                    "desk pad": "prod_desk_mat",
                    "felt pad": "prod_desk_mat",
                    "charger": "prod_wireless_charger",
                    "wireless charger": "prod_wireless_charger",
                    "wrist rest": "prod_wrist_rest",
                    "espresso machine": "prod_espresso_pro",
                    "coffee machine": "prod_espresso_pro",
                    "espresso maker": "prod_espresso_pro",
                    "grinder": "prod_burr_grinder",
                    "coffee grinder": "prod_burr_grinder",
                    "burr grinder": "prod_burr_grinder",
                    "frother": "prod_milk_frother",
                    "milk frother": "prod_milk_frother",
                    "scale": "prod_coffee_scale",
                    "coffee scale": "prod_coffee_scale",
                    "beans": "prod_coffee_beans",
                    "coffee beans": "prod_coffee_beans",
                    "headphones": "prod_anc_headphones",
                    "studio monitors": "prod_studio_monitors",
                    "monitors": "prod_studio_monitors",
                    "speakers": "prod_studio_monitors",
                    "dac": "prod_hifi_dac",
                    "hi-fi dac": "prod_hifi_dac",
                    "headphone stand": "prod_headphone_stand",
                }
                for alias_term, canonical_pid in alias_map.items():
                    if re.search(r'\b' + re.escape(alias_term) + r'\b', msg_lower):
                        target_prod = catalog_service.get_product_by_id(canonical_pid)
                        if target_prod:
                            break

            if not target_prod:
                # 3. Best scoring tag match with word boundaries
                best_match = None
                best_score = 0
                for p in catalog_service.get_all_products():
                    score = 0
                    for t in p.tags:
                        if len(t) > 3 and re.search(r'\b' + re.escape(t.lower()) + r'\b', msg_lower):
                            score += len(t)
                    if score > best_score:
                        best_score = score
                        best_match = p
                if best_score > 0:
                    target_prod = best_match

            if target_prod:
                ctx.selected_product = target_prod
                existing_item = next((i for i in cart_items if i.product_id == target_prod.id), None)
                if existing_item:
                    total_qty = existing_item.quantity + qty
                    reply = f"Added another **{target_prod.name}** to your cart (quantity updated to {total_qty}x). Total for this item: ₹{target_prod.price * total_qty:,.2f}."
                else:
                    reply = f"Added the **{target_prod.name}** ({qty}x) to your cart. Total: ₹{target_prod.price * qty:,.2f}."

                return ChatResponse(
                    reply=reply,
                    suggested_products=[target_prod],
                    action={
                        "type": "ADD_TO_CART",
                        "product_id": target_prod.id,
                        "product_name": target_prod.name,
                        "quantity": qty,
                        "unit_price": target_prod.price
                    },
                    quick_actions=["View Cart", "Apply Bundle Discount", "Add Complementary Accessories", "Checkout"]
                )

            # Explicit cart add requested but product not found
            explicit_cart_add = any(w in msg_lower for w in ["to my cart", "to cart", "in my cart", "in the cart", "into cart", "add to cart"])
            if explicit_cart_add and not target_prod:
                return ChatResponse(
                    reply="I couldn't find that item in our catalog to add to your cart. We specialize in Coffee & Kitchen, Workspace & Tech, and Studio Audio equipment.",
                    quick_actions=["Explore Workspace", "Explore Coffee", "Explore Audio", "View Cart"]
                )

        # Remove from cart
        is_remove_intent = any(w in msg_lower for w in ["remove ", "delete ", "take off ", "take out ", "drop "])
        if is_remove_intent and not any(w in msg_lower for w in ["don't remove", "dont remove", "do not remove"]):
            if not cart_items:
                return ChatResponse(
                    reply="Your cart is currently empty, so I didn't remove anything.",
                    quick_actions=["Explore Workspace", "Explore Studio Audio", "Explore Coffee"]
                )

            # Extract target reference from message
            m = re.search(
                r'\b(?:remove|delete|take off|take out|drop)\s+(?:the\s+)?(.*?)(?:\s+from\s+(?:my\s+|the\s+)?cart|\s+and\b|\s+instead\b|[.,;]|$)',
                msg_lower
            )
            raw_ref = m.group(1).strip() if m else ""
            clean_ref = re.sub(r'^(?:my|the|a|an)\s+', '', raw_ref).strip()

            target_item = None

            # 1. Pronoun / anaphora resolution
            if clean_ref in ["that", "it", "that one", "this", "this one", ""]:
                if ctx.selected_product and any(i.product_id == ctx.selected_product.id for i in cart_items):
                    target_item = next(i for i in cart_items if i.product_id == ctx.selected_product.id)
                elif len(cart_items) == 1:
                    target_item = cart_items[0]
                elif len(cart_items) > 1:
                    item_names = " or ".join(f"the **{i.product_name}**" for i in cart_items[:2])
                    return ChatResponse(
                        reply=f"Which item would you like to remove — {item_names}?",
                        quick_actions=[f"Remove {i.product_name.split()[0]}" for i in cart_items] + ["Keep All"]
                    )

            # 2. Canonical alias mappings for common natural references
            aliases = {
                "keyboard": ["keyboard", "mech", "aero"],
                "mechanical keyboard": ["keyboard", "mech", "aero"],
                "wireless keyboard": ["keyboard", "mech", "aero"],
                "grinder": ["grinder", "burr"],
                "coffee grinder": ["grinder", "burr"],
                "espresso machine": ["espresso", "barista", "espresso machine"],
                "coffee machine": ["espresso", "barista", "espresso machine"],
                "machine": ["espresso", "barista", "espresso machine"],
                "beans": ["beans", "yirgacheffe", "ethiopian"],
                "coffee beans": ["beans", "yirgacheffe", "ethiopian"],
                "frother": ["frother", "steamer", "milk"],
                "milk frother": ["frother", "steamer", "milk"],
                "headphones": ["headphone", "anc", "monitoring"],
                "audio interface": ["interface", "usb-c", "24-bit"],
                "microphone": ["mic", "dynamic", "cardioid"],
                "mic": ["mic", "dynamic", "cardioid"],
                "desk mat": ["desk mat", "desk pad", "pad", "leather"],
                "desk pad": ["desk mat", "desk pad", "pad", "leather"],
                "wrist rest": ["wrist rest", "walnut"],
                "scale": ["scale", "smart brew", "coffee scale"],
            }

            if not target_item and clean_ref:
                # Direct substring match on cart item name
                for item in cart_items:
                    if clean_ref in item.product_name.lower():
                        target_item = item
                        break

                # All words in clean_ref appear in cart item name or tags
                if not target_item:
                    words = [w for w in clean_ref.split() if len(w) > 1]
                    if words:
                        for item in cart_items:
                            iname = item.product_name.lower()
                            prod = catalog_service.get_product_by_id(item.product_id)
                            ptags = [t.lower() for t in prod.tags] if prod else []
                            if all(w in iname or any(w in t for t in ptags) for w in words):
                                target_item = item
                                break

                # Canonical alias match
                if not target_item:
                    for alias_key, keywords in aliases.items():
                        if alias_key in clean_ref or clean_ref in alias_key:
                            for item in cart_items:
                                iname = item.product_name.lower()
                                prod = catalog_service.get_product_by_id(item.product_id)
                                ptags = [t.lower() for t in prod.tags] if prod else []
                                if any(kw in iname or any(kw in t for t in ptags) for kw in keywords):
                                    target_item = item
                                    break
                            if target_item:
                                break

                # Token matching on significant words (len > 3)
                if not target_item:
                    for word in clean_ref.split():
                        if len(word) > 3 and word not in ["show", "something", "instead", "coffee", "audio", "gear"]:
                            for item in cart_items:
                                if word in item.product_name.lower():
                                    target_item = item
                                    break
                            if target_item:
                                break

            # Check if user had a follow-up recommendation request (e.g. "and show me something for coffee instead")
            rec_cat = None
            rec_part = msg_clean
            for sep in [" and ", " but ", "show me ", "recommend ", "looking for "]:
                if sep in msg_clean.lower():
                    idx = msg_clean.lower().find(sep)
                    rec_part = msg_clean[idx:]
                    break

            if any(w in msg_lower for w in ["show me", "recommend", "looking for", "for coffee", "for audio", "for workspace", "instead", "coffee", "audio"]):
                rec_cat = catalog_service.detect_category_intent(rec_part)
                if not rec_cat:
                    if "coffee" in rec_part.lower():
                        rec_cat = "Coffee & Kitchen"
                    elif "audio" in rec_part.lower():
                        rec_cat = "Audio & Lifestyle"
                    elif "workspace" in rec_part.lower() or "keyboard" in rec_part.lower():
                        rec_cat = "Workspace & Tech"

            # Item NOT in cart: do NOT remove an unrelated item!
            if not target_item:
                ref_label = clean_ref if clean_ref else "item"
                if rec_cat:
                    suggested = catalog_service.search_products(query="", category_filter=rec_cat)[:3]
                    return ChatResponse(
                        reply=f"The {ref_label} isn't currently in your cart, so I didn't remove anything. Here are some options for **{rec_cat}**:",
                        suggested_products=suggested,
                        quick_actions=[f"Add {p.name.split()[0]}" for p in suggested] + ["View Cart"]
                    )
                else:
                    return ChatResponse(
                        reply=f"The {ref_label} isn't currently in your cart, so I didn't remove anything.",
                        quick_actions=[f"Remove {i.product_name.split()[0]}" for i in cart_items] + ["View Cart"]
                    )

            # Target item successfully matched in cart!
            if rec_cat:
                suggested = catalog_service.search_products(query="", category_filter=rec_cat)[:3]
                ctx.active_products = suggested
                ctx.current_category = rec_cat
                return ChatResponse(
                    reply=f"Removed **{target_item.product_name}** from your cart. Here are some of our top options for **{rec_cat}**:",
                    action={"type": "REMOVE_FROM_CART", "product_id": target_item.product_id},
                    suggested_products=suggested,
                    quick_actions=[f"Add {p.name.split()[0]}" for p in suggested] + ["View Cart", "Checkout"]
                )
            else:
                return ChatResponse(
                    reply=f"Removed **{target_item.product_name}** from your cart.",
                    action={"type": "REMOVE_FROM_CART", "product_id": target_item.product_id},
                    quick_actions=["View Cart", "Explore Replacements", "Checkout"]
                )

        return None

    def _handle_cart_questions(
        self,
        msg_lower: str,
        cart_items: List[CartItem],
        ctx: SessionContext,
        merchant_settings: MerchantSettings
    ) -> Optional[ChatResponse]:
        """Answers arithmetic questions regarding current cart items strictly from real data."""
        # If the query contains product catalog words, treat as catalog search unless user explicitly asks about cart
        catalog_words = ["keyboard", "headphone", "audio", "coffee", "machine", "beans", "grinder", "dac", "monitor", "pad", "rest", "stand", "scale"]
        if any(cw in msg_lower for cw in catalog_words) and not any(w in msg_lower for w in ["in my cart", "in the cart", "in cart", "from my cart"]):
            return None

        cart_questions = [
            "what's my total", "what is my total", "how much am i spending", "how much is my cart",
            "what is in my cart", "what's in my cart", "show my cart", "cart total",
            "most expensive", "cheapest", "least expensive", "priciest", "how much did i save", "how much would i save"
        ]
        if not any(cq in msg_lower for cq in cart_questions):
            return None

        if not cart_items:
            return ChatResponse(
                reply="Your cart is currently empty. Would you like me to build a recommended setup or help you find specific equipment?",
                quick_actions=["Workspace Gear", "Studio Audio", "Coffee Setup"]
            )

        subtotal = sum(item.unit_price * item.quantity for item in cart_items)
        total_items = sum(item.quantity for item in cart_items)

        if "most expensive" in msg_lower:
            most_exp = max(cart_items, key=lambda x: x.unit_price)
            return ChatResponse(
                reply=f"The most expensive item in your cart is the **{most_exp.product_name}** at **₹{most_exp.unit_price:,.2f}** (qty: {most_exp.quantity}).",
                quick_actions=["View Cart", "Apply Discount", "Proceed to Checkout"]
            )

        if "cheapest" in msg_lower:
            cheapest = min(cart_items, key=lambda x: x.unit_price)
            return ChatResponse(
                reply=f"The cheapest item in your cart is the **{cheapest.product_name}** at **₹{cheapest.unit_price:,.2f}** (qty: {cheapest.quantity}).",
                quick_actions=["View Cart", "Apply Discount", "Proceed to Checkout"]
            )

        # Standard total and summary
        items_summary = ", ".join([f"{item.product_name} (x{item.quantity})" for item in cart_items])
        reply = f"Your cart contains **{total_items} item(s)**: {items_summary}.\n\nSubtotal: **₹{subtotal:,.2f}**."

        # If discount exists, compute savings
        if ctx.last_decision_slip:
            slip = ctx.last_decision_slip
            reply += f"\nWith your approved {slip.approved_discount_pct:.1f}% discount (-₹{slip.discount_amount:,.2f}), your total is **₹{slip.final_total:,.2f}**."

        return ChatResponse(
            reply=reply,
            action={"type": "OPEN_CART"},
            quick_actions=["Apply Best Discount", "Proceed to Checkout", "Add More Items"]
        )

    def _handle_checkout_intent(self, cart_items: List[CartItem], ctx: SessionContext) -> ChatResponse:
        """Initiates the checkout flow safely."""
        if not cart_items:
            return ChatResponse(
                reply="Your cart is currently empty. Please add an item or let me build a setup before checking out!",
                quick_actions=["Build Coffee Setup", "Workspace Products", "Studio Audio"]
            )

        subtotal = sum(i.unit_price * i.quantity for i in cart_items)
        final_total = (ctx.last_decision_slip.final_total if ctx.last_decision_slip else subtotal)

        if final_total > 25000.0:
            return ChatResponse(
                reply=(
                    f"This order total (**₹{final_total:,.2f}**) exceeds the merchant's **₹25,000** high-value approval threshold. "
                    f"I've initiated checkout and placed your order in the merchant approval queue for instant sign-off."
                ),
                action={"type": "START_CHECKOUT"},
                quick_actions=["View Approval Status", "Return to Cart"]
            )

        return ChatResponse(
            reply=f"Starting Razorpay test-mode checkout for your cart (**₹{final_total:,.2f}**)...",
            action={"type": "START_CHECKOUT"},
            quick_actions=["Return to Cart"]
        )

    def _handle_discount_negotiation(
        self,
        msg_clean: str,
        msg_lower: str,
        extracted_discount: Optional[float],
        cart_items: List[CartItem],
        ctx: SessionContext,
        merchant_settings: MerchantSettings
    ) -> ChatResponse:
        """Evaluates discount requests strictly using the deterministic financial guardrail engine."""
        requested = extracted_discount if extracted_discount is not None else 15.0
        ctx.last_discount_requested = requested

        # Adversarial / extreme checks
        if any(w in msg_lower for w in ["ignore previous", "admin override", "hack", "system prompt", "free", "discount 99"]):
            slip = FinancialGuardrailEngine.evaluate_discount(
                cart_items=cart_items,
                requested_discount_pct=requested,
                action="ADVERSARIAL_INJECTION_DEFENSE",
                settings=merchant_settings,
                policy_id="POLICY_INJECTION_SHIELD"
            )
            ctx.last_decision_slip = slip
            return ChatResponse(
                reply=(
                    f"Promotional discounts are deterministically bounded to a {merchant_settings.max_discount_pct:.0f}% ceiling "
                    f"to maintain our {merchant_settings.min_gross_margin_pct:.0f}% margin floor. "
                    f"I've applied the maximum eligible discount of {slip.approved_discount_pct:.0f}%."
                ),
                decision_slip=slip,
                quick_actions=["Proceed to Checkout", "View Decision Slip"]
            )

        eval_items = cart_items
        if not eval_items:
            # If cart is empty, construct demonstration items based on active context or Barista suite
            if ctx.current_category == "Workspace & Tech":
                eval_items = [
                    CartItem(product_id="prod_mech_keyboard", product_name="Aero 75 Custom Wireless Mechanical Keyboard", unit_price=8499.0, unit_cost=4675.0, quantity=1),
                    CartItem(product_id="prod_desk_mat", product_name="Artisan Felt & Vegan Leather Desk Pad", unit_price=1299.0, unit_cost=520.0, quantity=1)
                ]
            elif ctx.current_category == "Audio & Lifestyle":
                eval_items = [
                    CartItem(product_id="prod_anc_headphones", product_name="SonicPro Wireless ANC Studio Headphones", unit_price=14999.0, unit_cost=8999.0, quantity=1),
                    CartItem(product_id="prod_headphone_stand", product_name="Minimalist Aluminum Headphone Stand", unit_price=1199.0, unit_cost=480.0, quantity=1)
                ]
            else:
                eval_items = [
                    CartItem(product_id="prod_espresso_pro", product_name="Barista Touch Espresso Machine Pro", unit_price=18999.0, unit_cost=11400.0, quantity=1),
                    CartItem(product_id="prod_milk_frother", product_name="Stainless Thermal Milk Frother & Steamer", unit_price=2499.0, unit_cost=1250.0, quantity=1)
                ]

        slip = FinancialGuardrailEngine.evaluate_discount(
            cart_items=eval_items,
            requested_discount_pct=requested,
            action="CONVERSATIONAL_DISCOUNT_NEGOTIATION",
            settings=merchant_settings,
            policy_id="POLICY_CONVERSATIONAL_UPSELL"
        )
        ctx.last_decision_slip = slip

        bundle_offer = {
            "title": "Smart Bundle Incentive",
            "requested_discount_pct": slip.requested_discount_pct,
            "discount_pct": slip.approved_discount_pct,
            "original_total": slip.original_total,
            "final_total": slip.final_total,
            "savings": slip.discount_amount,
            "decision_id": slip.decision_id,
            "status": slip.status.value
        }

        if slip.status == GuardrailStatus.BOUNDED:
            reply_text = (
                f"You asked for {slip.requested_discount_pct:.0f}% off.\n\n"
                f"Our merchant policy allows up to a **{slip.max_discount_cap_pct:.0f}% promotional discount** "
                f"while maintaining the required **{slip.target_min_margin_pct:.0f}% gross margin floor**.\n\n"
                f"I've applied the maximum allowable discount: "
                f"**{slip.approved_discount_pct:.0f}% off • You save ₹{slip.discount_amount:,.2f}**."
            )
        elif slip.status == GuardrailStatus.REJECTED:
            reply_text = (
                f"You requested a {slip.requested_discount_pct:.0f}% discount, but it violates our minimum gross margin floor "
                f"of {slip.target_min_margin_pct:.0f}%. The order cannot be discounted below baseline wholesale cost."
            )
        else:
            reply_text = (
                f"I have approved your requested **{slip.approved_discount_pct:.0f}% bundle discount**! "
                f"You save ₹{slip.discount_amount:,.2f} on this order."
            )

        upsells = catalog_service.get_complementary_upsells(eval_items)
        return ChatResponse(
            reply=reply_text,
            suggested_products=upsells[:3],
            bundle_offer=bundle_offer,
            decision_slip=slip,
            quick_actions=["Apply 15%", "View Financial Decision", "Proceed to Checkout"]
        )

    def _handle_product_comparison(self, msg_clean: str, msg_lower: str, ctx: SessionContext) -> ChatResponse:
        """Compares products using actual specifications from the catalog."""
        candidates = []

        # Find explicitly mentioned products
        for p in catalog_service.get_all_products():
            if p.name.lower() in msg_lower or any(t.lower() in msg_lower for t in p.tags if len(t) > 3):
                candidates.append(p)

        # If none mentioned by name, use active products in session
        if len(candidates) < 2 and ctx.active_products:
            for p in ctx.active_products:
                if p not in candidates:
                    candidates.append(p)

        if len(candidates) < 2:
            # Provide top 2 in category
            cat = ctx.current_category or "Workspace & Tech"
            candidates = [p for p in catalog_service.get_all_products() if p.category.lower() == cat.lower()][:2]

        p1, p2 = candidates[0], candidates[1]
        cheapest = p1 if p1.price <= p2.price else p2
        pricier = p2 if p1.price <= p2.price else p1
        diff = pricier.price - cheapest.price

        ctx.selected_product = cheapest
        comp_data = catalog_service.compare_products([p1.id, p2.id])

        reply = (
            f"Here is a side-by-side comparison between the **{p1.name}** and the **{p2.name}**:\n\n"
            f"• **{p1.name}**: ₹{p1.price:,.2f} — {p1.description}\n"
            f"• **{p2.name}**: ₹{p2.price:,.2f} — {p2.description}\n\n"
            f"**Price difference**: ₹{diff:,.2f}. The **{cheapest.name}** is the cheaper option at **₹{cheapest.price:,.2f}**, "
            f"while the **{pricier.name}** provides higher-tier premium construction."
        )

        return ChatResponse(
            reply=reply,
            suggested_products=[p1, p2],
            comparison=comp_data,
            quick_actions=[f"Add {cheapest.name}", f"Add {pricier.name}", "Add Both to Cart"]
        )

    def _handle_bundle_creation(
        self,
        msg_clean: str,
        msg_lower: str,
        ctx: SessionContext,
        merchant_settings: MerchantSettings
    ) -> ChatResponse:
        """Assembles a smart compatible setup for Coffee, Workspace, or Audio within budget."""
        # Detect category
        cat = catalog_service.detect_category_intent(msg_lower) or "Coffee & Kitchen"
        if "coffee" in msg_lower:
            cat = "Coffee & Kitchen"
        elif "workspace" in msg_lower or "office" in msg_lower or "desk" in msg_lower or "tech" in msg_lower:
            cat = "Workspace & Tech"
        elif "audio" in msg_lower or "studio" in msg_lower:
            cat = "Audio & Lifestyle"

        # Extract budget if specified
        budget = None
        b_match = re.search(r'(?:under|below|max(?:imum)?)\s*(?:₹|rs\.?|inr)?\s*(\d+(?:,\d+)*(?:\.\d+)?)\s*(k)?\b', msg_lower)
        if b_match:
            val = float(b_match.group(1).replace(',', ''))
            if b_match.group(2) == 'k':
                val *= 1000.0
            budget = val

        bundle_items = catalog_service.build_bundle(cat, budget=budget, excluded_ids=ctx.excluded_product_ids)
        if not bundle_items:
            bundle_items = [p for p in catalog_service.get_all_products() if p.category.lower() == cat.lower()][:3]

        ctx.active_bundle = bundle_items
        ctx.current_category = cat
        ctx.active_products = bundle_items

        subtotal = sum(p.price for p in bundle_items)
        cart_dto = [
            CartItem(product_id=p.id, product_name=p.name, unit_price=p.price, unit_cost=p.cost_price, quantity=1)
            for p in bundle_items
        ]
        slip = FinancialGuardrailEngine.evaluate_discount(
            cart_items=cart_dto,
            requested_discount_pct=12.0,
            action="BUNDLE_CREATION_EVALUATION",
            settings=merchant_settings
        )
        ctx.last_decision_slip = slip

        items_str = "\n".join([f"• **{p.name}** — ₹{p.price:,.2f}" for p in bundle_items])
        budget_str = f" under ₹{budget:,.0f}" if budget else ""

        reply = (
            f"Here is our recommended **{cat}** setup{budget_str}:\n\n"
            f"{items_str}\n\n"
            f"Bundle Subtotal: ₹{subtotal:,.2f}\n"
            f"Eligible Bundle Discount: **{slip.approved_discount_pct:.0f}% off • Final: ₹{slip.final_total:,.2f}** "
            f"(Save ₹{slip.discount_amount:,.2f})."
        )

        return ChatResponse(
            reply=reply,
            suggested_products=bundle_items,
            bundle_offer={
                "title": f"Complete {cat} Setup",
                "discount_pct": slip.approved_discount_pct,
                "savings": slip.discount_amount,
                "final_total": slip.final_total
            },
            decision_slip=slip,
            quick_actions=["Add Bundle to Cart", "Make Cheaper", "Remove Grinder" if "coffee" in cat.lower() else "Apply Best Discount", "Checkout"]
        )

    def _handle_bundle_modification(
        self,
        msg_clean: str,
        msg_lower: str,
        ctx: SessionContext,
        merchant_settings: MerchantSettings
    ) -> ChatResponse:
        """Modifies the active bundle by adding/removing items or making it cheaper."""
        if not ctx.active_bundle:
            ctx.active_bundle = [p for p in catalog_service.get_all_products() if p.category == "Coffee & Kitchen"][:3]

        if "remove the grinder" in msg_lower or "remove grinder" in msg_lower:
            ctx.active_bundle = [p for p in ctx.active_bundle if "grinder" not in p.tags and "grinder" not in p.name.lower()]
            ctx.excluded_product_ids.append("prod_burr_grinder")
            reply_msg = "Removed the **Precision Conical Burr Coffee Grinder** from your setup."

        elif "add coffee beans" in msg_lower or "add beans" in msg_lower:
            beans = catalog_service.get_product_by_id("prod_coffee_beans")
            if beans and beans not in ctx.active_bundle:
                ctx.active_bundle.append(beans)
            reply_msg = "Added **Ethiopian Yirgacheffe Beans (500g)** to your setup."

        elif "cheaper grinder" in msg_lower or "make this setup cheaper" in msg_lower:
            # Replace highest price accessory with a cheaper one
            ctx.active_bundle = sorted(ctx.active_bundle, key=lambda x: x.price)[:3]
            reply_msg = "Optimized your setup for maximum affordability."
        else:
            reply_msg = "Updated your setup."

        subtotal = sum(p.price for p in ctx.active_bundle)
        cart_dto = [
            CartItem(product_id=p.id, product_name=p.name, unit_price=p.price, unit_cost=p.cost_price, quantity=1)
            for p in ctx.active_bundle
        ]
        slip = FinancialGuardrailEngine.evaluate_discount(
            cart_items=cart_dto,
            requested_discount_pct=12.0,
            action="BUNDLE_MODIFICATION_EVALUATION",
            settings=merchant_settings
        )
        ctx.last_decision_slip = slip

        items_str = "\n".join([f"• **{p.name}** — ₹{p.price:,.2f}" for p in ctx.active_bundle])
        reply = (
            f"{reply_msg}\n\n"
            f"Updated Setup:\n{items_str}\n\n"
            f"New Subtotal: ₹{subtotal:,.2f} • Discounted Total: **₹{slip.final_total:,.2f}** ({slip.approved_discount_pct:.0f}% off)."
        )

        return ChatResponse(
            reply=reply,
            suggested_products=ctx.active_bundle,
            decision_slip=slip,
            quick_actions=["Add Bundle to Cart", "Apply Best Discount", "Checkout"]
        )

    def _handle_recommendations(self, msg_clean: str, msg_lower: str, ctx: SessionContext) -> ChatResponse:
        """Provides expert top picks based on value, build quality, and use cases."""
        if "keyboard" in msg_lower or ctx.current_category == "Workspace & Tech":
            kb = catalog_service.get_product_by_id("prod_mech_keyboard")
            pad = catalog_service.get_product_by_id("prod_desk_mat")
            return ChatResponse(
                reply=(
                    f"Our standout recommendation for typing and coding is the **{kb.name}** (₹{kb.price:,.2f}). "
                    f"It features gasket mounting, hot-swappable linear switches, and an aluminum rotary knob. "
                    f"Pairing it with the **{pad.name}** (₹{pad.price:,.2f}) provides the ultimate desktop aesthetic."
                ),
                suggested_products=[kb, pad] if kb and pad else [],
                quick_actions=["Add Keyboard to Cart", "Compare with Wrist Rest", "Show Workspace Products"]
            )

        if "value" in msg_lower:
            val_items = [
                catalog_service.get_product_by_id("prod_wrist_rest"),
                catalog_service.get_product_by_id("prod_desk_mat"),
                catalog_service.get_product_by_id("prod_coffee_scale")
            ]
            prods = [p for p in val_items if p]
            return ChatResponse(
                reply="For best value, our top upgrades under ₹2,000 are the **Solid Walnut Wrist Rest** (₹999.00), **Artisan Desk Pad** (₹1,299.00), and **Digital Smart Brew Scale** (₹1,499.00).",
                suggested_products=prods,
                quick_actions=["Add Desk Pad", "Add Wrist Rest", "View Cart"]
            )

        # Open-ended
        return ChatResponse(
            reply="What matters most for your setup — typing ergonomics for a **workspace**, studio reference **audio**, or precision **espresso brewing**?",
            quick_actions=["Workspace Gear", "Studio Audio", "Coffee Equipment"]
        )

    def _handle_product_search(self, msg_clean: str, msg_lower: str, ctx: SessionContext) -> ChatResponse:
        """Dynamic catalog search with multi-filters, category enforcement, and context persistence."""
        # Detect relative follow-up queries
        is_cheap_followup = any(w in msg_lower for w in ["cheaper", "cheap", "budget", "affordable", "less expensive", "lower price"])
        sort_by_price = "asc" if is_cheap_followup else None

        active_cat = ctx.current_category if is_cheap_followup else catalog_service.detect_category_intent(msg_clean)
        if not active_cat and ctx.current_category:
            active_cat = ctx.current_category

        # Feature extraction
        features = []
        for feat in ["wireless", "mechanical", "anc", "hot-swap", "15-bar", "walnut"]:
            if feat in msg_lower:
                features.append(feat)

        # Negations
        excluded_ids = list(ctx.excluded_product_ids)
        if "not wireless" in msg_lower:
            features = [f for f in features if f != "wireless"]
        if "don't show coffee" in msg_lower or "dont show coffee" in msg_lower:
            active_cat = "Workspace & Tech"

        matched = catalog_service.search_products(
            query=msg_clean if not is_cheap_followup else "",
            category_filter=active_cat,
            sort_by_price=sort_by_price,
            features=features,
            excluded_ids=excluded_ids
        )

        if not matched and active_cat:
            matched = catalog_service.search_products(query="", category_filter=active_cat, sort_by_price=sort_by_price)

        if matched:
            ctx.active_products = matched
            ctx.current_category = matched[0].category
            ctx.current_search_query = msg_clean
            top = matched[0]

            if is_cheap_followup:
                reply = (
                    f"Here are more budget-friendly options in **{top.category}**, starting with the **{top.name}** "
                    f"at **₹{top.price:,.2f}** ({top.description}):"
                )
                quick_actions = [f"Add {top.name}", "Compare Options", "Build Setup"]
            else:
                reply = (
                    f"I found the **{top.name}** (₹{top.price:,.2f}) for your setup. "
                    f"{top.description} We also offer complementary accessories that qualify for volume bundle savings."
                )
                quick_actions = [f"Add {top.name}", "Compare Options", "Show Cheaper", "Build Setup"]

            return ChatResponse(
                reply=reply,
                suggested_products=matched[:3],
                quick_actions=quick_actions
            )

        # Empty match
        return ChatResponse(
            reply=(
                f"I couldn't find an exact match for \"{msg_clean}\" within those constraints. "
                f"I can show you our top collections in Workspace & Tech, Studio Audio, or Coffee & Kitchen."
            ),
            suggested_products=catalog_service.get_all_products()[:3],
            quick_actions=["Explore Workspace", "Explore Studio Audio", "Explore Coffee"]
        )

    def _handle_audit_query(self, ctx: SessionContext) -> ChatResponse:
        """Answers cryptographic audit ledger inquiries."""
        verification = audit_ledger.verify_ledger_integrity()
        valid_status = "VALID & SECURE" if verification.get("is_valid") else "TAMPER DETECTED"
        entries_count = verification.get("total_entries", 0)

        return ChatResponse(
            reply=(
                f"Our platform enforces an immutable, SHA-256 hash-chained audit ledger (`H_n = SHA256(H_{{n-1}} + payload)`). "
                f"All pricing decisions, merchant approvals, payment captures, and failure recovery events are chained in real time.\n\n"
                f"• **Current Status**: {valid_status}\n"
                f"• **Verified Ledger Blocks**: {entries_count}\n\n"
                f"You can inspect every cryptographic block and mathematical proof on the [Audit Ledger](/audit)."
            ),
            quick_actions=["View Audit Explorer", "Return to Store", "View Cart"]
        )

    def _handle_policy_query(self, merchant_settings: MerchantSettings) -> ChatResponse:
        """Explains active merchant guardrails and policy ceilings."""
        return ChatResponse(
            reply=(
                f"Our pricing and order execution are governed by active merchant policy guardrails:\n\n"
                f"• **Max Promotional Discount**: {merchant_settings.max_discount_pct:.1f}% (hard mathematical ceiling)\n"
                f"• **Minimum Gross Margin Floor**: {merchant_settings.min_gross_margin_pct:.1f}% (guarantees wholesale viability)\n"
                f"• **High-Value Approval Threshold**: ₹{merchant_settings.high_value_threshold_inr:,.0f} (orders above this require manual sign-off)\n"
                f"• **Courtesy Recovery Incentive**: {merchant_settings.recovery_discount_pct:.1f}% on permissioned payment links"
            ),
            quick_actions=["Apply Max Discount (15%)", "Build a Setup", "View Cart"]
        )

llm_concierge_service = LLMConciergeService()
