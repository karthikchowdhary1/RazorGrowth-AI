import re
from typing import List, Optional, Dict, Set, Any
from ..models import Product, CartItem

# Pre-seeded rich catalog with authentic pricing, wholesale costs, margins, and complementary pairings
MOCK_PRODUCTS: List[Product] = [
    Product(
        id="prod_espresso_pro",
        name="Barista Touch Espresso Machine Pro",
        category="Coffee & Kitchen",
        price=18999.0,
        cost_price=11400.0,
        margin_pct=40.0,
        stock=15,
        description="Commercial-grade 15-bar Italian pump espresso machine with PID temperature control, dual thermoblock, and micro-foam steam wand.",
        image_url="https://images.unsplash.com/photo-1517668808822-9ebb02f2a0e6?w=600&auto=format&fit=crop&q=80",
        tags=["espresso", "coffee", "machine", "barista", "kitchen", "brewer", "latte", "cappuccino", "15-bar", "pid"],
        complementary_ids=["prod_milk_frother", "prod_coffee_beans", "prod_burr_grinder", "prod_coffee_scale"],
        bundle_discount_eligible=True
    ),
    Product(
        id="prod_milk_frother",
        name="Stainless Thermal Milk Frother & Steamer",
        category="Coffee & Kitchen",
        price=2499.0,
        cost_price=1250.0,
        margin_pct=50.0,
        stock=40,
        description="Automatic hot and cold milk frother for velvety lattes, cappuccinos, and iced cold foam in 60 seconds.",
        image_url="https://images.unsplash.com/photo-1534432182912-63863115e106?w=600&auto=format&fit=crop&q=80",
        tags=["milk", "frother", "steamer", "latte", "coffee", "accessories", "foam"],
        complementary_ids=["prod_espresso_pro", "prod_coffee_beans"],
        bundle_discount_eligible=True
    ),
    Product(
        id="prod_coffee_beans",
        name="Ethiopian Yirgacheffe Single-Origin Beans (500g)",
        category="Coffee & Kitchen",
        price=899.0,
        cost_price=450.0,
        margin_pct=49.9,
        stock=85,
        description="Freshly roasted specialty whole-bean coffee featuring floral jasmine, citrus bergamot, and sweet peach notes.",
        image_url="https://images.unsplash.com/photo-1559056199-641a0ac8b55e?w=600&auto=format&fit=crop&q=80",
        tags=["beans", "specialty", "coffee", "roast", "organic", "arabica", "yirgacheffe", "whole bean"],
        complementary_ids=["prod_espresso_pro", "prod_burr_grinder"],
        bundle_discount_eligible=True
    ),
    Product(
        id="prod_burr_grinder",
        name="Precision Conical Burr Coffee Grinder",
        category="Coffee & Kitchen",
        price=4999.0,
        cost_price=2750.0,
        margin_pct=45.0,
        stock=22,
        description="38 custom grind settings from ultra-fine espresso to coarse French press with anti-static stainless steel burrs.",
        image_url="https://images.unsplash.com/photo-1514432324607-a09d9b4aefdd?w=600&auto=format&fit=crop&q=80",
        tags=["grinder", "burr", "coffee", "precision", "barista", "grind"],
        complementary_ids=["prod_espresso_pro", "prod_coffee_beans"],
        bundle_discount_eligible=True
    ),
    Product(
        id="prod_coffee_scale",
        name="Digital Smart Brew Scale with Timer",
        category="Coffee & Kitchen",
        price=1499.0,
        cost_price=750.0,
        margin_pct=50.0,
        stock=35,
        description="0.1g ultra-precise coffee scale with integrated auto-timer, silicone heat mat, and rechargeable USB-C battery.",
        image_url="https://images.unsplash.com/photo-1518832553480-cd0e625ed3e6?w=600&auto=format&fit=crop&q=80",
        tags=["scale", "timer", "coffee", "pour over", "measure", "precision", "brewing"],
        complementary_ids=["prod_espresso_pro", "prod_burr_grinder"],
        bundle_discount_eligible=True
    ),
    Product(
        id="prod_mech_keyboard",
        name="Aero 75 Custom Wireless Mechanical Keyboard",
        category="Workspace & Tech",
        price=8499.0,
        cost_price=4675.0,
        margin_pct=45.0,
        stock=18,
        description="Gasket-mounted mechanical keyboard with pre-lubed linear switches, hot-swappable PCB, and CNC aluminum knob. Tri-mode wireless & Bluetooth.",
        image_url="https://images.unsplash.com/photo-1587829741301-dc798b83add3?w=600&auto=format&fit=crop&q=80",
        tags=["keyboard", "mechanical", "wireless", "bluetooth", "typing", "switches", "hot-swap", "gasket", "desk", "workspace", "gaming", "programming"],
        complementary_ids=["prod_wrist_rest", "prod_desk_mat", "prod_wireless_charger"],
        bundle_discount_eligible=True
    ),
    Product(
        id="prod_desk_mat",
        name="Artisan Felt & Vegan Leather Desk Pad",
        category="Workspace & Tech",
        price=1299.0,
        cost_price=520.0,
        margin_pct=60.0,
        stock=60,
        description="Dual-sided 90x40cm premium water-resistant desk mat. Soft natural felt on one side, smooth faux leather on reverse.",
        image_url="https://images.unsplash.com/photo-1527864550417-7fd91fc51a46?w=600&auto=format&fit=crop&q=80",
        tags=["desk mat", "mat", "pad", "leather", "setup", "minimal", "workspace", "desk"],
        complementary_ids=["prod_mech_keyboard", "prod_wireless_charger"],
        bundle_discount_eligible=True
    ),
    Product(
        id="prod_wireless_charger",
        name="3-in-1 MagSnap Fast Wireless Charging Stand",
        category="Workspace & Tech",
        price=2999.0,
        cost_price=1500.0,
        margin_pct=50.0,
        stock=45,
        description="Simultaneously powers phone, smartwatch, and wireless earbuds with 15W high-speed magnetic alignment.",
        image_url="https://images.unsplash.com/photo-1586953208448-b95a79798f07?w=600&auto=format&fit=crop&q=80",
        tags=["charger", "magsafe", "wireless", "dock", "charging", "stand", "desk", "workspace"],
        complementary_ids=["prod_mech_keyboard", "prod_desk_mat"],
        bundle_discount_eligible=True
    ),
    Product(
        id="prod_wrist_rest",
        name="Solid Walnut Ergonomic Keyboard Wrist Rest",
        category="Workspace & Tech",
        price=999.0,
        cost_price=400.0,
        margin_pct=60.0,
        stock=50,
        description="Crafted from 100% natural American walnut hardwood with ergonomic slope to prevent wrist strain during long typing sessions.",
        image_url="https://images.unsplash.com/photo-1618384887929-16ec33fab9ef?w=600&auto=format&fit=crop&q=80",
        tags=["wrist rest", "wrist", "rest", "walnut", "wood", "ergonomic", "keyboard", "typing", "workspace"],
        complementary_ids=["prod_mech_keyboard"],
        bundle_discount_eligible=True
    ),
    Product(
        id="prod_anc_headphones",
        name="SonicPro Wireless ANC Studio Headphones",
        category="Audio & Lifestyle",
        price=14999.0,
        cost_price=8999.0,
        margin_pct=40.0,
        stock=12,
        description="Hi-Res wireless studio headphones with hybrid active noise cancellation (ANC), 40-hour battery life, and ultra-plush memory foam.",
        image_url="https://images.unsplash.com/photo-1505740420928-5e560c06d30e?w=600&auto=format&fit=crop&q=80",
        tags=["headphones", "headphone", "audio", "anc", "noise cancellation", "music", "bluetooth", "wireless", "studio", "sound"],
        complementary_ids=["prod_headphone_stand", "prod_hifi_dac"],
        bundle_discount_eligible=True
    ),
    Product(
        id="prod_studio_monitors",
        name="SonicPro Active 5-Inch Studio Monitors (Pair)",
        category="Audio & Lifestyle",
        price=14999.0,
        cost_price=8999.0,
        margin_pct=40.0,
        stock=8,
        description="Bi-amplified nearfield reference studio monitors with Kevlar woofers, waveguide tweeters, and acoustic room tuning switches.",
        image_url="https://images.unsplash.com/photo-1545454675-3531b543be5d?w=600&auto=format&fit=crop&q=80",
        tags=["monitors", "speakers", "studio", "audio", "sound", "nearfield", "active", "reference"],
        complementary_ids=["prod_hifi_dac", "prod_anc_headphones"],
        bundle_discount_eligible=True
    ),
    Product(
        id="prod_hifi_dac",
        name="AcousticFlow Wireless 32-Bit Hi-Fi DAC & Amp",
        category="Audio & Lifestyle",
        price=4999.0,
        cost_price=2500.0,
        margin_pct=50.0,
        stock=25,
        description="Audiophile 32-bit/384kHz ES9038Q2M USB-C DAC and balanced headphone amplifier with LDAC Bluetooth 5.2 receiver.",
        image_url="https://images.unsplash.com/photo-1546435770-a3e426bf472b?w=600&auto=format&fit=crop&q=80",
        tags=["dac", "amp", "hifi", "audio", "lossless", "bluetooth", "wireless", "audiophile", "sound"],
        complementary_ids=["prod_anc_headphones", "prod_studio_monitors"],
        bundle_discount_eligible=True
    ),
    Product(
        id="prod_headphone_stand",
        name="Minimalist Aluminum Headphone Stand",
        category="Audio & Lifestyle",
        price=1199.0,
        cost_price=480.0,
        margin_pct=60.0,
        stock=40,
        description="Sleek anodized aerospace aluminum desktop stand with weighted silicone non-slip base and curved vegan leather rest.",
        image_url="https://images.unsplash.com/photo-1584677626646-7c8f83690304?w=600&auto=format&fit=crop&q=80",
        tags=["headphone stand", "stand", "aluminum", "desk", "audio", "minimal", "headphones"],
        complementary_ids=["prod_anc_headphones"],
        bundle_discount_eligible=True
    )
]

# ID Aliases for cross-compatibility between short UI IDs and full canonical IDs
ID_ALIASES: Dict[str, str] = {
    "prod_esp_01": "prod_espresso_pro",
    "prod_esp_02": "prod_milk_frother",
    "prod_esp_03": "prod_coffee_scale",
    "prod_desk_01": "prod_mech_keyboard",
    "prod_desk_02": "prod_desk_mat",
    "prod_aud_01": "prod_anc_headphones",
    "prod_aud_02": "prod_headphone_stand",
    "prod_monitors_01": "prod_studio_monitors",
    "prod_dac_01": "prod_hifi_dac",
}

STOP_WORDS: Set[str] = {
    "i", "im", "i'm", "looking", "for", "a", "an", "the", "want", "need", 
    "find", "show", "me", "recommend", "suggest", "some", "good", "best", 
    "give", "can", "you", "please", "with", "and", "or", "to", "in", "of", 
    "about", "what", "is", "which", "one", "gear", "equipment", "setup", 
    "products", "item", "items", "tell", "like", "get", "have", "any"
}

CATEGORY_KEYWORDS: Dict[str, Set[str]] = {
    "Workspace & Tech": {
        "keyboard", "keyboards", "typing", "mechanical", "switches", "switch", 
        "keycaps", "mouse", "mice", "desk", "mat", "pad", "charger", "charging", 
        "dock", "magsafe", "wrist", "rest", "walnut", "workspace", "tech", 
        "ergonomic", "productivity", "office", "work", "monitor", "pc", "laptop",
        "programming", "coder", "developer"
    },
    "Coffee & Kitchen": {
        "coffee", "espresso", "latte", "cappuccino", "brew", "brewing", "brewer",
        "grinder", "grind", "burr", "frother", "milk", "steamer", "steam", 
        "beans", "roast", "barista", "kitchen", "pour", "over", "scale", 
        "yirgacheffe", "ethiopian", "cafe"
    },
    "Audio & Lifestyle": {
        "audio", "sound", "headphone", "headphones", "anc", "music", "studio", 
        "listening", "acoustic", "earbuds", "earbud", "speakers", "speaker", 
        "dac", "monitors", "stand", "bluetooth", "wireless", "hi-fi", "lossless", 
        "audiophile", "hifi", "amp", "amplifier"
    }
}

class CatalogService:
    @staticmethod
    def get_all_products() -> List[Product]:
        return MOCK_PRODUCTS

    @staticmethod
    def get_product_by_id(product_id: str) -> Optional[Product]:
        canonical_id = ID_ALIASES.get(product_id, product_id)
        for product in MOCK_PRODUCTS:
            if product.id == canonical_id or product.id == product_id:
                return product
        return None

    @staticmethod
    def detect_category_intent(query: str) -> Optional[str]:
        """Identifies primary category intent from query keywords."""
        tokens = re.findall(r'\b[a-zA-Z0-9_\-\']+\b', query.lower())
        category_scores: Dict[str, int] = {cat: 0 for cat in CATEGORY_KEYWORDS}

        for token in tokens:
            for cat, keywords in CATEGORY_KEYWORDS.items():
                if token in keywords:
                    category_scores[cat] += 1

        top_cat, top_score = max(category_scores.items(), key=lambda x: x[1])
        return top_cat if top_score > 0 else None

    @staticmethod
    def search_products(
        query: str, 
        category_filter: Optional[str] = None,
        sort_by_price: Optional[str] = None, # "asc" | "desc"
        min_price: Optional[float] = None,
        max_price: Optional[float] = None,
        features: Optional[List[str]] = None,
        excluded_ids: Optional[List[str]] = None
    ) -> List[Product]:
        """
        Semantic, multi-attribute and keyword ranking retrieval layer.
        Guarantees query relevance, rejects disjoint catalog items, and applies constraints.
        """
        query_clean = query.strip().lower()
        is_cheap_intent = any(w in query_clean for w in ["cheap", "cheaper", "cheapest", "budget", "affordable", "less expensive", "low cost", "lower price"])
        is_premium_intent = any(w in query_clean for w in ["premium", "flagship", "pro", "high end", "high-end", "expensive", "best"])

        # Extract explicit price bounds from query if not passed
        if max_price is None:
            price_match = re.search(r'(?:under|below|less than|max(?:imum)?)\s*(?:₹|rs\.?|inr)?\s*(\d+(?:,\d+)*(?:\.\d+)?)\s*(k)?\b', query_clean)
            if price_match:
                val = float(price_match.group(1).replace(',', ''))
                if price_match.group(2) == 'k':
                    val *= 1000.0
                max_price = val

        if min_price is None:
            min_match = re.search(r'(?:above|over|more than|min(?:imum)?)\s*(?:₹|rs\.?|inr)?\s*(\d+(?:,\d+)*(?:\.\d+)?)\s*(k)?\b', query_clean)
            if min_match:
                val = float(min_match.group(1).replace(',', ''))
                if min_match.group(2) == 'k':
                    val *= 1000.0
                min_price = val

        # Feature tokens to check
        feature_check = list(features or [])
        for feat in ["wireless", "bluetooth", "mechanical", "anc", "hot-swap", "15-bar", "gasket", "walnut"]:
            if feat in query_clean and feat not in feature_check:
                feature_check.append(feat)

        detected_category = category_filter or CatalogService.detect_category_intent(query_clean)

        # Base filter function
        def passes_filters(p: Product) -> bool:
            if excluded_ids and p.id in excluded_ids:
                return False
            if min_price is not None and p.price < min_price:
                return False
            if max_price is not None and p.price > max_price:
                return False
            if detected_category and p.category.lower() != detected_category.lower():
                return False
            if feature_check:
                p_text = f"{p.name} {p.description} {' '.join(p.tags)}".lower()
                for f in feature_check:
                    if f.lower() not in p_text:
                        return False
            return True

        if not query_clean:
            products = [p for p in MOCK_PRODUCTS if passes_filters(p)]
            if is_cheap_intent or sort_by_price == "asc":
                products.sort(key=lambda p: p.price)
            elif is_premium_intent or sort_by_price == "desc":
                products.sort(key=lambda p: p.price, reverse=True)
            return products

        # Tokenize query
        raw_tokens = re.findall(r'\b[a-zA-Z0-9_\-\']+\b', query_clean)
        meaningful_tokens = [t for t in raw_tokens if t not in STOP_WORDS and len(t) > 1]

        scored_products: List[tuple[Product, float]] = []

        for p in MOCK_PRODUCTS:
            if not passes_filters(p):
                continue

            score = 0.0
            p_name_lower = p.name.lower()
            p_desc_lower = p.description.lower()
            p_cat_lower = p.category.lower()
            p_tags_lower = [t.lower() for t in p.tags]

            # Category boost
            if detected_category and p.category.lower() == detected_category.lower():
                score += 60.0

            # Exact phrase match in name
            if query_clean in p_name_lower:
                score += 150.0

            # Token matching
            for token in meaningful_tokens:
                if token in p_name_lower:
                    score += 50.0
                elif any(token in word for word in p_name_lower.split()):
                    score += 25.0

                if any(token == tag for tag in p_tags_lower):
                    score += 40.0
                elif any(token in tag for tag in p_tags_lower):
                    score += 20.0

                if token in p_cat_lower:
                    score += 30.0

                if token in p_desc_lower:
                    score += 15.0

            if score > 0:
                scored_products.append((p, score))

        # Sort products
        if is_cheap_intent or sort_by_price == "asc":
            scored_products.sort(key=lambda x: x[0].price)
        elif is_premium_intent or sort_by_price == "desc":
            scored_products.sort(key=lambda x: x[0].price, reverse=True)
        else:
            scored_products.sort(key=lambda x: x[1], reverse=True)

        results = [p for p, _ in scored_products]

        # If zero results after keyword scoring but category and filters match, return matching category products
        if not results and detected_category:
            cat_products = [p for p in MOCK_PRODUCTS if passes_filters(p)]
            if is_cheap_intent or sort_by_price == "asc":
                cat_products.sort(key=lambda p: p.price)
            elif is_premium_intent or sort_by_price == "desc":
                cat_products.sort(key=lambda p: p.price, reverse=True)
            return cat_products

        return results

    @staticmethod
    def get_complementary_upsells(cart_items: List[CartItem]) -> List[Product]:
        """Identifies high-affinity complementary products not already in the cart."""
        cart_product_ids = {
            ID_ALIASES.get(item.product_id, item.product_id) for item in cart_items
        } | {item.product_id for item in cart_items}

        recommended_ids = set()
        for item in cart_items:
            product = CatalogService.get_product_by_id(item.product_id)
            if product:
                for comp_id in product.complementary_ids:
                    canonical_comp_id = ID_ALIASES.get(comp_id, comp_id)
                    if canonical_comp_id not in cart_product_ids and comp_id not in cart_product_ids:
                        recommended_ids.add(canonical_comp_id)

        recommendations = []
        for prod_id in recommended_ids:
            p = CatalogService.get_product_by_id(prod_id)
            if p and p.stock > 0:
                recommendations.append(p)
        return recommendations

    @staticmethod
    def compare_products(product_ids: List[str]) -> Dict[str, Any]:
        """Compares two or more products side-by-side using actual catalog specifications."""
        products = []
        for pid in product_ids:
            p = CatalogService.get_product_by_id(pid)
            if p and p not in products:
                products.append(p)

        if not products:
            return {"products": [], "summary": "No products found for comparison."}

        cheapest = min(products, key=lambda x: x.price)
        most_expensive = max(products, key=lambda x: x.price)
        diff = most_expensive.price - cheapest.price

        items_summary = []
        for p in products:
            items_summary.append({
                "id": p.id,
                "name": p.name,
                "category": p.category,
                "price": p.price,
                "description": p.description,
                "tags": p.tags[:4]
            })

        return {
            "products": items_summary,
            "cheapest_id": cheapest.id,
            "cheapest_name": cheapest.name,
            "most_expensive_id": most_expensive.id,
            "price_difference": diff,
            "item_count": len(products)
        }

    @staticmethod
    def build_bundle(
        category: str,
        budget: Optional[float] = None,
        excluded_ids: Optional[List[str]] = None
    ) -> List[Product]:
        """Dynamically assembles a compatible, complementary product bundle for a given category and budget."""
        cat_lower = category.lower()
        excluded = set(excluded_ids or [])

        available = [
            p for p in MOCK_PRODUCTS 
            if p.category.lower() == cat_lower and p.id not in excluded
        ]

        if not available:
            return []

        # Category bundle templates
        if "coffee" in cat_lower:
            # Desired order: Machine -> Grinder/Frother -> Scale -> Beans
            priority_order = [
                "prod_espresso_pro",
                "prod_burr_grinder",
                "prod_milk_frother",
                "prod_coffee_scale",
                "prod_coffee_beans"
            ]
        elif "workspace" in cat_lower or "tech" in cat_lower:
            # Desired order: Keyboard -> Desk Pad -> Wrist Rest -> Charger
            priority_order = [
                "prod_mech_keyboard",
                "prod_desk_mat",
                "prod_wrist_rest",
                "prod_wireless_charger"
            ]
        elif "audio" in cat_lower:
            # Desired order: Headphones/Monitors -> DAC -> Stand
            priority_order = [
                "prod_anc_headphones",
                "prod_hifi_dac",
                "prod_headphone_stand",
                "prod_studio_monitors"
            ]
        else:
            priority_order = [p.id for p in available]

        bundle: List[Product] = []
        current_total = 0.0

        for pid in priority_order:
            prod = CatalogService.get_product_by_id(pid)
            if prod and prod in available:
                if budget is not None:
                    if current_total + prod.price <= budget:
                        bundle.append(prod)
                        current_total += prod.price
                else:
                    bundle.append(prod)
                    current_total += prod.price

        # If budget was too low for the primary anchor product, pick the cheapest items that fit
        if not bundle and budget is not None:
            sorted_by_price = sorted(available, key=lambda x: x.price)
            for prod in sorted_by_price:
                if current_total + prod.price <= budget:
                    bundle.append(prod)
                    current_total += prod.price

        return bundle

catalog_service = CatalogService()
