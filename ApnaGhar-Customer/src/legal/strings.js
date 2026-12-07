// Interface labels of the legal pages. Legal TEXT is never machine translated: it comes from the published version of each language.
import { useI18n } from "../navfeatures/i18n";

const S = {
  en: {
    home: "Home", legal: "Legal", centre: "Legal & Policies", effective: "Effective date", updated: "Last updated", version: "Version", contents: "Table of contents",
    search: "Search within this page", matches: "matches", noMatches: "No matches", print: "Print / Save as PDF", related: "Related policies", support: "Contact support",
    help: "Questions about this page?", top: "Back to top", loading: "Loading…", retry: "Retry", error: "This page could not be loaded. Please check your connection and try again.",
    unpublishedTitle: "This document has not been published yet", unpublished: "It is being prepared. Please contact support if you need this information now.",
    fallback: "An approved translation in your selected language is not available yet, so this page is shown in", none: "No documents have been published yet.",
    faqTitle: "Frequently Asked Questions", faqSearch: "Search questions", all: "All", noFaq: "No questions match your search.",
    agreeStart: "I agree to ApnaGhar's", and: "and", terms: "Terms & Conditions", privacy: "Privacy Policy", opensNew: "opens in a new tab", versionShort: "version",
    listing: "Property Listing Guidelines", builder: "Builder & Developer Policy", safety: "Safety & Security Guidelines", refund: "Refund Policy",
    cancellation: "Cancellation Policy", grievance: "Grievance Redressal", disclaimer: "Disclaimer", cookies: "Cookie Policy", about: "About Us", faq: "FAQs",
    before: "Please read", reTitle: "Our policies have been updated", reText: "Please review the updated documents and accept them to continue.",
    reAgree: "I have read and agree to the updated documents listed above.", accept: "Accept", later: "Remind me later", reError: "Please tick the box to accept the updated policies.",
    whatChanged: "What changed",
  },
  mr: {
    home: "मुख्यपृष्ठ", legal: "कायदेविषयक", centre: "कायदेविषयक व धोरणे", effective: "लागू होण्याची तारीख", updated: "शेवटचे अद्यतन", version: "आवृत्ती", contents: "अनुक्रमणिका",
    search: "या पृष्ठावर शोधा", matches: "जुळण्या", noMatches: "काहीही आढळले नाही", print: "प्रिंट / PDF म्हणून जतन करा", related: "संबंधित धोरणे", support: "सहाय्याशी संपर्क करा",
    help: "या पृष्ठाबद्दल प्रश्न आहेत?", top: "वर जा", loading: "लोड होत आहे…", retry: "पुन्हा प्रयत्न करा", error: "हे पृष्ठ लोड करता आले नाही. कृपया इंटरनेट तपासून पुन्हा प्रयत्न करा.",
    unpublishedTitle: "हा दस्तऐवज अद्याप प्रकाशित झालेला नाही", unpublished: "तो तयार केला जात आहे. ही माहिती आत्ताच हवी असल्यास कृपया सहाय्याशी संपर्क करा.",
    fallback: "तुम्ही निवडलेल्या भाषेतील मंजूर भाषांतर अद्याप उपलब्ध नाही, म्हणून हे पृष्ठ पुढील भाषेत दाखवले आहे:", none: "अद्याप कोणतेही दस्तऐवज प्रकाशित झालेले नाहीत.",
    faqTitle: "वारंवार विचारले जाणारे प्रश्न", faqSearch: "प्रश्न शोधा", all: "सर्व", noFaq: "तुमच्या शोधाशी जुळणारे प्रश्न नाहीत.",
    agreeStart: "मी ApnaGhar च्या", and: "आणि", terms: "अटी व शर्ती", privacy: "गोपनीयता धोरण", agreeEnd: "यांना सहमत आहे", opensNew: "नवीन टॅबमध्ये उघडते", versionShort: "आवृत्ती",
    listing: "मालमत्ता जाहिरात मार्गदर्शक तत्त्वे", builder: "बिल्डर व डेव्हलपर धोरण", safety: "सुरक्षा मार्गदर्शक तत्त्वे", refund: "परतावा धोरण",
    cancellation: "रद्द करण्याचे धोरण", grievance: "तक्रार निवारण", disclaimer: "अस्वीकरण", cookies: "कुकी धोरण", about: "आमच्याबद्दल", faq: "प्रश्नोत्तरे",
    before: "कृपया वाचा", reTitle: "आमची धोरणे अद्यतनित झाली आहेत", reText: "कृपया अद्यतनित दस्तऐवज पाहा आणि पुढे जाण्यासाठी स्वीकारा.",
    reAgree: "वर नमूद केलेले अद्यतनित दस्तऐवज मी वाचले असून मला मान्य आहेत.", accept: "स्वीकारा", later: "नंतर आठवण करा", reError: "अद्यतनित धोरणे स्वीकारण्यासाठी कृपया बॉक्सवर खूण करा.",
    whatChanged: "काय बदलले",
  },
  hi: {
    home: "होम", legal: "कानूनी", centre: "कानूनी जानकारी और नीतियाँ", effective: "प्रभावी तिथि", updated: "अंतिम अद्यतन", version: "संस्करण", contents: "विषय सूची",
    search: "इस पृष्ठ में खोजें", matches: "परिणाम", noMatches: "कोई परिणाम नहीं", print: "प्रिंट / PDF के रूप में सहेजें", related: "संबंधित नीतियाँ", support: "सहायता से संपर्क करें",
    help: "इस पृष्ठ के बारे में प्रश्न हैं?", top: "ऊपर जाएँ", loading: "लोड हो रहा है…", retry: "फिर कोशिश करें", error: "यह पृष्ठ लोड नहीं हो सका। कृपया अपना कनेक्शन जाँचकर फिर कोशिश करें।",
    unpublishedTitle: "यह दस्तावेज़ अभी प्रकाशित नहीं हुआ है", unpublished: "इसे तैयार किया जा रहा है। यह जानकारी अभी चाहिए तो कृपया सहायता से संपर्क करें।",
    fallback: "आपकी चुनी हुई भाषा में स्वीकृत अनुवाद अभी उपलब्ध नहीं है, इसलिए यह पृष्ठ इस भाषा में दिखाया गया है:", none: "अभी कोई दस्तावेज़ प्रकाशित नहीं हुआ है।",
    faqTitle: "अक्सर पूछे जाने वाले प्रश्न", faqSearch: "प्रश्न खोजें", all: "सभी", noFaq: "आपकी खोज से कोई प्रश्न मेल नहीं खाता।",
    agreeStart: "मैं ApnaGhar के", and: "और", terms: "नियम व शर्तें", privacy: "गोपनीयता नीति", agreeEnd: "से सहमत हूँ", opensNew: "नए टैब में खुलता है", versionShort: "संस्करण",
    listing: "संपत्ति लिस्टिंग दिशानिर्देश", builder: "बिल्डर और डेवलपर नीति", safety: "सुरक्षा दिशानिर्देश", refund: "रिफंड नीति",
    cancellation: "रद्दीकरण नीति", grievance: "शिकायत निवारण", disclaimer: "अस्वीकरण", cookies: "कुकी नीति", about: "हमारे बारे में", faq: "सामान्य प्रश्न",
    before: "कृपया पढ़ें", reTitle: "हमारी नीतियाँ अद्यतन हुई हैं", reText: "कृपया अद्यतन दस्तावेज़ देखें और आगे बढ़ने के लिए स्वीकार करें।",
    reAgree: "ऊपर दिए गए अद्यतन दस्तावेज़ मैंने पढ़ लिए हैं और मैं सहमत हूँ।", accept: "स्वीकार करें", later: "बाद में याद दिलाएँ", reError: "अद्यतन नीतियाँ स्वीकार करने के लिए कृपया बॉक्स पर निशान लगाएँ।",
    whatChanged: "क्या बदला",
  },
};
export const LANG_NAME = { en: "English", mr: "मराठी", hi: "हिंदी" };
export const useLegalText = () => {
  const { lang } = useI18n();
  return { lang, s: (k) => (S[lang] || S.en)[k] ?? S.en[k] ?? "" };
};
export const formatDate = (value, lang) => {
  if (!value) return "—";
  const d = new Date(value.length === 10 ? `${value}T00:00:00` : value);
  return Number.isNaN(d.getTime()) ? value : d.toLocaleDateString(`${lang}-IN`, { day: "numeric", month: "long", year: "numeric" });
};
