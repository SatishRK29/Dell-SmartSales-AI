
from database.db import get_products


def has_dedicated_gpu(product):
    """Check whether a laptop has dedicated graphics."""

    gpu = str(product.get("gpu") or "").strip().lower()

    if not gpu:
        return False

    integrated_keywords = [
        "integrated",
        "intel uhd",
        "intel iris",
        "radeon graphics",
        "shared graphics",
        "none",
        "not available"
    ]

    return not any(
        keyword in gpu for keyword in integrated_keywords
    )


def recommend_laptops(
    budget=None,
    use_case=None,
    preferred_category=None,
    limit=3
):
    """
    Recommend laptops based on customer requirements.

    Factors:
    - Customer budget
    - Intended usage
    - Preferred category
    - GPU availability
    - RAM capacity
    """

    products = get_products()

    if not products:
        return []

    use_case = (use_case or "").lower()
    preferred_category = (preferred_category or "").lower()

    if budget is not None:
        budget = float(budget)

    scored_products = []

    for product in products:

        score = 0
        reasons = []

        price = float(product.get("price") or 0)

        category = str(
            product.get("category") or ""
        ).lower()

        ram = int(product.get("ram_gb") or 0)

        gpu_available = has_dedicated_gpu(product)

        # 1. Budget matching
        if budget is not None:

            if price <= budget:
                score += 40
                reasons.append("Within your budget")
            else:
                score -= 20
                reasons.append("Above your budget")

        # 2. Preferred category matching
        if preferred_category:

            if preferred_category in category:
                score += 20
                reasons.append(
                    "Matches your preferred category"
                )

        # 3. Gaming requirements
        if any(word in use_case for word in [
            "gaming", "game", "gamer"
        ]):

            if "gaming" in category:
                score += 25
                reasons.append("Suitable for gaming")

            if gpu_available:
                score += 10
                reasons.append(
                    "Dedicated graphics available"
                )

        # 4. Design, editing and VFX requirements
        elif any(word in use_case for word in [
            "design",
            "editing",
            "creative",
            "video",
            "vfx",
            "3d",
            "rendering"
        ]):

            if gpu_available:
                score += 20
                reasons.append(
                    "Dedicated GPU for graphics workloads"
                )

            if ram >= 16:
                score += 15
                reasons.append(
                    "Good RAM capacity for creative work"
                )

            if ram >= 32:
                score += 10
                reasons.append(
                    "Excellent RAM capacity"
                )

        # 5. Office and study requirements
        elif any(word in use_case for word in [
            "office",
            "study",
            "student",
            "business",
            "work",
            "browsing"
        ]):

            score += 10
            reasons.append(
                "Suitable for everyday productivity"
            )

        # 6. General RAM matching
        if ram >= 16:
            score += 5

        # 7. Save recommendation
        scored_products.append({
            **product,
            "match_score": score,
            "recommendation_reasons": reasons,
            "has_dedicated_gpu": gpu_available
        })

    # 8. Prefer products within customer budget
    if budget is not None:

        within_budget = [
            product
            for product in scored_products
            if float(product["price"]) <= budget
        ]

        # If none fit, return closest alternatives
        if within_budget:
            scored_products = within_budget

    # 9. Sort by score and price
    scored_products.sort(
        key=lambda product: (
            -product["match_score"],
            float(product["price"])
        )
    )

    # 10. Return top recommendations
    return scored_products[:max(1, int(limit))]


def format_recommendations(products):
    """Format laptop recommendations for the AI agent."""

    if not products:
        return (
            "Sorry, no active laptops are currently available "
            "in our product database."
        )

    response = [
        "Here are your recommended Dell laptops:\n"
    ]

    for index, product in enumerate(products, start=1):

        gpu_status = (
            "Dedicated graphics"
            if product.get("has_dedicated_gpu")
            else "Integrated or unspecified graphics"
        )

        reasons = product.get(
            "recommendation_reasons", []
        )

        response.append(
            f"{index}. {product['name']}\n"
            f"   Price: Rs. {float(product['price']):,.0f}\n"
            f"   Category: {product.get('category') or 'Not specified'}\n"
            f"   Processor: {product.get('processor') or 'Not specified'}\n"
            f"   RAM: {product.get('ram_gb') or 'Not specified'} GB\n"
            f"   Storage: {product.get('storage_gb') or 'Not specified'} GB\n"
            f"   GPU: {product.get('gpu') or 'Not specified'}\n"
            f"   Graphics type: {gpu_status}\n"
            f"   Match score: {product['match_score']}\n"
            f"   Reasons: {', '.join(reasons) if reasons else 'General match'}\n"
        )

    return "\n".join(response)
