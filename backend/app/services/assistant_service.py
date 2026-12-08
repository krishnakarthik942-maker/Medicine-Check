from typing import Dict, Any
from sqlalchemy.orm import Session
from app.services import medicine_service

SUPPORTED_LANGUAGES = [
    {"code": "en", "name": "English", "native_name": "English"},
    {"code": "hi", "name": "Hindi", "native_name": "हिन्दी"},
    {"code": "kn", "name": "Kannada", "native_name": "ಕನ್ನಡ"},
    {"code": "te", "name": "Telugu", "native_name": "తెలుగు"},
]

EMERGENCY_KEYWORDS = [
    "chest pain",
    "difficulty breathing",
    "shortness of breath",
    "unconscious",
    "severe allergic",
    "swelling of face",
    "anaphylaxis",
    "overdose",
    "bleeding",
]

EMERGENCY_RESPONSES = {
    "en": "EMERGENCY WARNING: If you or someone else is experiencing severe symptoms (such as chest pain, trouble breathing, or severe allergic reaction), please call emergency services (108 or 112 in India) or go to the nearest hospital immediately.",
    "hi": "आपातकालीन चेतावनी: यदि आपको या किसी अन्य व्यक्ति को गंभीर लक्षण (जैसे सीने में दर्द, सांस लेने में कठिनाई, या गंभीर एलर्जी) हो रहे हैं, तो कृपया तुरंत आपातकालीन सेवाओं (भारत में 108 या 112) पर कॉल करें या निकटतम अस्पताल जाएं।",
    "kn": "ತುರ್ತು ಎಚ್ಚರಿಕೆ: ನಿಮಗೆ ಅಥವಾ ಬೇರೆಯವರಿಗೆ ತೀವ್ರವಾದ ಲಕ್ಷಣಗಳು (ಎದೆ ನೋವು, ಉಸಿರಾಟದ ತೊಂದರೆ, ಅಥವಾ ತೀವ್ರ ಅಲರ್ಜಿ) ಕಂಡುಬಂದರೆ, ದಯವಿಟ್ಟು ತಕ್ಷಣ ತುರ್ತು ಸೇವೆಗಳಿಗೆ (ಭಾರತದಲ್ಲಿ 108 ಅಥವಾ 112) ಕರೆ ಮಾಡಿ ಅಥವಾ ಹತ್ತಿರದ ಆಸ್ಪತ್ರೆಗೆ ಹೋಗಿ.",
    "te": "అత్యవసర హెచ్చరిక: మీకు లేదా మరెవరికైనా తీవ్రమైన లక్షణాలు (ఛాతీ నొప్పి, శ్వాస తీసుకోవడంలో ఇబ్బంది, లేదా తీవ్రమైన అలెర్జీ) ఉంటే, దయచేసి వెంటనే అత్యవసర సేవలకు (భారతదేశంలో 108 లేదా 112) కాల్ చేయండి లేదా సమీపంలోని ఆసుపత్రికి వెళ్లండి.",
}

CONSULT_ADVICE = {
    "en": "Always consult a qualified doctor or pharmacist before starting, stopping, or changing any medication.",
    "hi": "कोई भी दवा शुरू करने, बंद करने या बदलने से पहले हमेशा योग्य डॉक्टर या फार्मासिस्ट से सलाह लें।",
    "kn": "ಯಾವುದೇ ಔಷಧಿಯನ್ನು ಪ್ರಾರಂಭಿಸುವ, ನಿಲ್ಲಿಸುವ ಅಥವಾ ಬದಲಾಯಿಸುವ ಮೊದಲು ಯಾವಾಗಲೂ ಅರ್ಹ ವೈದ್ಯರು ಅಥವಾ ಔಷಧಿಕಾರರನ್ನು ಸಂಪರ್ಕಿಸಿ.",
    "te": "ఏదైనా మందును ప్రారంభించే, ఆపే లేదా మార్చే ముందు ఎల్లప్పుడూ అర్హత కలిగిన వైద్యుడు లేదా ఫార్మసిస్ట్‌ను సంప్రదించండి.",
}


def generate_assistant_reply(db: Session, message: str, language: str = "en") -> Dict[str, Any]:
    lang = language if language in {"en", "hi", "kn", "te"} else "en"
    lower_msg = message.lower()

    if any(kw in lower_msg for kw in EMERGENCY_KEYWORDS):
        return {
            "language": lang,
            "reply": EMERGENCY_RESPONSES[lang],
            "is_emergency": True,
            "matched_medicine": None,
        }

    # Search database for any mentioned medicine
    words = [w.strip("?,.") for w in message.split() if len(w.strip("?,.")) >= 3]
    matched_med = None
    for word in words:
        _, items = medicine_service.search_medicines(db, q=word, limit=1)
        if items:
            matched_med = items[0]
            break

    if matched_med:
        uses = matched_med.approved_uses or "Information not available in the verified database."
        warnings = matched_med.warnings or "Information not available in the verified database."
        reply = (
            f"{matched_med.brand_name} ({matched_med.generic_name}, {matched_med.strength}): "
            f"Uses: {uses} "
            f"Important warnings: {warnings} "
            f"Status: {matched_med.verification_status.value}. "
            f"{CONSULT_ADVICE[lang]}"
        )
        return {
            "language": lang,
            "reply": reply,
            "is_emergency": False,
            "matched_medicine": {
                "id": matched_med.id,
                "brand_name": matched_med.brand_name,
                "verification_status": matched_med.verification_status.value,
            },
        }

    fallback = {
        "en": f"I could not find a specific medicine matching your question in our database. {CONSULT_ADVICE['en']}",
        "hi": f"मुझे हमारे डेटाबेस में आपके प्रश्न से मेल खाने वाली कोई विशिष्ट दवा नहीं मिली। {CONSULT_ADVICE['hi']}",
        "kn": f"ನಮ್ಮ ಡೇಟಾಬೇಸ್‌ನಲ್ಲಿ ನಿಮ್ಮ ಪ್ರಶ್ನೆಗೆ ಹೊಂದಿಕೆಯಾಗುವ ನಿರ್ದಿಷ್ಟ ಔಷಧಿ ಕಂಡುಬಂದಿಲ್ಲ. {CONSULT_ADVICE['kn']}",
        "te": f"మా డేటాబేస్‌లో మీ ప్రశ్నకు సరిపోయే నిర్దిష్ట మందు కనుగొనబడలేదు. {CONSULT_ADVICE['te']}",
    }
    return {
        "language": lang,
        "reply": fallback[lang],
        "is_emergency": False,
        "matched_medicine": None,
    }
