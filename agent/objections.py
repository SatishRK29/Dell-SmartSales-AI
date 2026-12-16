
"""
Dell SmartSales AI - Customer Objection Handling
"""

OBJECTION_RESPONSES = {
    "price": {
        "keywords": [
            "expensive", "too costly", "high price",
            "too much", "cheaper", "budget"
        ],
        "response": (
            "I understand that budget is important. "
            "We can explore Dell laptops within your budget "
            "without compromising your essential requirements. "
            "May I know your preferred budget?"
        )
    },

    "discount": {
        "keywords": [
            "discount", "offer", "deal",
            "reduce price", "lower price"
        ],
        "response": (
            "I understand you are looking for the best deal. "
            "I can help you explore available Dell offers. "
            "Which laptop model are you interested in?"
        )
    },

    "competitor": {
        "keywords": [
            "competitor", "other brand", "hp",
            "lenovo", "asus", "acer", "cheaper elsewhere"
        ],
        "response": (
            "That's understandable. Comparing brands is a good idea. "
            "I can help you compare specifications, performance, "
            "features and pricing so you can make an informed decision."
        )
    },

    "thinking": {
        "keywords": [
            "think about it", "need time",
            "not sure", "decide later",
            "will think", "later"
        ],
        "response": (
            "Of course! Take your time. "
            "Choosing the right laptop is important. "
            "Would you like me to summarise the best options "
            "so you can compare them later?"
        )
    },

    "confusion": {
        "keywords": [
            "confused", "which laptop",
            "which one", "not understand",
            "help me choose"
        ],
        "response": (
            "No problem! I can help you find the right laptop. "
            "May I know whether you need it for gaming, "
            "office work, studies or creative applications?"
        )
    },

    "trust": {
        "keywords": [
            "trust", "reliable", "warranty",
            "quality", "durability"
        ],
        "response": (
            "I understand that reliability matters. "
            "We can review the product specifications, "
            "warranty coverage and available support options "
            "before you make a decision."
        )
    }
}


def detect_objection(message):
    """
    Identify the customer's objection.
    """

    if not message:
        return "general"

    message = message.lower().strip()

    for objection_type, details in OBJECTION_RESPONSES.items():

        for keyword in details["keywords"]:

            if keyword in message:
                return objection_type

    return "general"


def handle_objection(message):
    """
    Generate a response to the detected objection.
    """

    objection_type = detect_objection(message)

    if objection_type == "general":
        return {
            "objection": "general",
            "response": (
                "I understand your concern. "
                "Could you tell me a little more about "
                "what is stopping you from choosing a laptop?"
            )
        }

    return {
        "objection": objection_type,
        "response": OBJECTION_RESPONSES[
            objection_type
        ]["response"]
    }


def get_objection_summary(message):
    """
    Generate a readable objection report.
    """

    result = handle_objection(message)

    return (
        "CUSTOMER OBJECTION REPORT\n"
        "-------------------------\n"
        f"Customer message: {message}\n"
        f"Detected objection: {result['objection']}\n\n"
        f"AI response:\n{result['response']}"
    )
