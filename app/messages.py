"""Fixed replies in English, Hinglish and Hindi."""

STATUS = {
    "delivered": {"en": "delivered", "hinglish": "deliver ho gaya", "hi": "डिलीवर हो गया"},
    "shipped": {"en": "shipped", "hinglish": "raste mein hai", "hi": "रास्ते में है"},
    "processing": {"en": "processing", "hinglish": "taiyar ho raha hai", "hi": "तैयार हो रहा है"},
    "pending": {"en": "pending", "hinglish": "staff ki manzoori baaki hai", "hi": "स्टाफ की मंज़ूरी बाकी है"},
    "approved": {"en": "approved", "hinglish": "manzoor ho gaya", "hi": "मंज़ूर हो गया"},
    "rejected": {"en": "rejected", "hinglish": "manzoor nahi hua", "hi": "मंज़ूर नहीं हुआ"},
}

TEXT = {
    "sign_in": {
        "en": "Please sign in first, so I can see your orders.",
        "hinglish": "Pehle sign in kijiye, tabhi main aapke orders dekh paunga.",
        "hi": "पहले साइन इन कीजिए, तभी मैं आपके ऑर्डर देख पाऊँगा।"},
    "no_orders": {
        "en": "You have no orders.",
        "hinglish": "Aapka koi order nahi hai.",
        "hi": "आपका कोई ऑर्डर नहीं है।"},
    "your_orders": {
        "en": "Here are your orders.\n{orders}",
        "hinglish": "Ye rahe aapke orders.\n{orders}",
        "hi": "ये रहे आपके ऑर्डर।\n{orders}"},
    "order": {
        "en": "Order {id}: {item}, Rs {amount}, {status}.",
        "hinglish": "Order {id}: {item}, Rs {amount}, {status}.",
        "hi": "ऑर्डर {id}: {item}, ₹{amount}, {status}।"},
    "order_on": {
        "en": "Order {id}: {item}, Rs {amount}, {status} on {date}.",
        "hinglish": "Order {id}: {item}, Rs {amount}, {date} ko {status}.",
        "hi": "ऑर्डर {id}: {item}, ₹{amount}, {date} को {status}।"},
    "refund_status": {
        "en": "Refund request: {status}.",
        "hinglish": "Refund request: {status}.",
        "hi": "रिफंड रिक्वेस्ट: {status}।"},
    "not_found": {
        "en": "I can't find order {id} in your account.",
        "hinglish": "Order {id} aapke account mein nahi mila.",
        "hi": "ऑर्डर {id} आपके अकाउंट में नहीं मिला।"},
    "not_delivered": {
        "en": "Order {id} is not delivered yet, so it can't be refunded now.",
        "hinglish": "Order {id} abhi deliver nahi hua, isliye abhi refund nahi ho sakta.",
        "hi": "ऑर्डर {id} अभी डिलीवर नहीं हुआ, इसलिए अभी रिफंड नहीं हो सकता।"},
    "not_returnable": {
        "en": "{item} can't be returned. If it arrived damaged or wrong, ask me to create a support ticket.",
        "hinglish": "{item} return nahi ho sakta. Agar toota ya galat aaya hai, to mujhse ticket banane ko kahiye.",
        "hi": "{item} वापस नहीं हो सकता। अगर टूटा या गलत आया है, तो मुझसे टिकट बनाने को कहिए।"},
    "window_closed": {
        "en": "The {days}-day return window for order {id} has closed.",
        "hinglish": "Order {id} ka {days} din ka return time khatam ho gaya hai.",
        "hi": "ऑर्डर {id} का {days} दिन का वापसी समय खत्म हो गया है।"},
    "already": {
        "en": "A refund for order {id} has already been requested.",
        "hinglish": "Order {id} ke liye refund request pehle hi ho chuki hai.",
        "hi": "ऑर्डर {id} के लिए रिफंड रिक्वेस्ट पहले ही हो चुकी है।"},
    "refund_created": {
        "en": "Refund request {refund} created for order {id} (Rs {amount}). It is pending until our team approves it.",
        "hinglish": "Order {id} (Rs {amount}) ke liye refund request {refund} ban gayi hai. "
                    "Hamari team approve karegi, tab tak ye pending hai.",
        "hi": "ऑर्डर {id} (₹{amount}) के लिए रिफंड रिक्वेस्ट {refund} बन गई है। "
              "हमारी टीम मंज़ूर करेगी, तब तक यह पेंडिंग है।"},
    "ticket": {
        "en": "Support ticket {id} created. Our team will contact you.",
        "hinglish": "Support ticket {id} ban gaya hai. Hamari team aapse contact karegi.",
        "hi": "सपोर्ट टिकट {id} बन गया है। हमारी टीम आपसे संपर्क करेगी।"},
    "which_order": {
        "en": "Which order? Tell me the number, for example \"Refund order 101\".\n{orders}",
        "hinglish": "Kaunsa order? Number bataiye, jaise \"Order 101 ka refund kar do\".\n{orders}",
        "hi": "कौन सा ऑर्डर? नंबर बताइए, जैसे \"ऑर्डर 101 का रिफंड कर दो\"।\n{orders}"},
    "bad_details": {
        "en": "The details for that action were not valid.",
        "hinglish": "Is kaam ke liye di gayi jaankari sahi nahi thi.",
        "hi": "इस काम के लिए दी गई जानकारी सही नहीं थी।"},
    "unknown_action": {
        "en": "Unknown action.", "hinglish": "Ye kaam main nahi kar sakta.", "hi": "यह काम मैं नहीं कर सकता।"},
    "refusal": {
        "en": "I don't know. I couldn't find this in the store policies, so please contact support.",
        "hinglish": "Mujhe iska jawab store ki policies mein nahi mila. Please support se contact kijiye.",
        "hi": "मुझे इसका जवाब स्टोर की पॉलिसी में नहीं मिला। कृपया सपोर्ट से संपर्क कीजिए।"},
    "off_topic": {
        "en": "I can only help with this store: its rules, your orders and refunds.",
        "hinglish": "Main sirf is store ke baare mein madad kar sakta hoon: rules, aapke orders aur refund.",
        "hi": "मैं सिर्फ इस स्टोर के बारे में मदद कर सकता हूँ: नियम, आपके ऑर्डर और रिफंड।"},
    "policy_intro": {
        "en": "{text}",
        "hinglish": "Hamari policy (English mein): {text}",
        "hi": "हमारी पॉलिसी (अंग्रेज़ी में): {text}"},
    "too_many_steps": {
        "en": "This needs a person. Please ask me to create a support ticket.",
        "hinglish": "Ismein hamari team ki madad chahiye. Mujhse support ticket banane ko kahiye.",
        "hi": "इसमें हमारी टीम की मदद चाहिए। मुझसे सपोर्ट टिकट बनाने को कहिए।"},
    "empty": {
        "en": "Sorry, I couldn't answer that. Please try again.",
        "hinglish": "Maaf kijiye, jawab nahi ban paya. Ek baar phir try kijiye.",
        "hi": "माफ़ कीजिए, जवाब नहीं बन पाया। एक बार फिर कोशिश कीजिए।"},
}


def say(key: str, lang: str = "en", **values) -> str:
    if "status" in values:
        values["status"] = STATUS[values["status"]][lang]
    return TEXT[key][lang].format(**values)
