"""Starting drafts written for ApnaGhar from what the platform actually does. They are DRAFTS: none is publishable until every
"[ADMIN INPUT REQUIRED: ...]" item is filled in and a qualified legal review is recorded. Contact details come from Admin > General
Settings; anything not recorded there is left for the administrator and never invented."""
from html import escape


def need(what):
    return f'[ADMIN INPUT REQUIRED: {what}]'


def _facts(general):
    g = general or {}

    def have(key, label):
        v = str(g.get(key) or '').strip()
        return escape(v) if v else need(label)
    email, phone = str(g.get('emaild_id') or '').strip(), str(g.get('contact') or '').strip()
    return {
        'entity': have('business_name', 'registered legal name of the business operating ApnaGhar'),
        'address': have('office_address', 'full registered office address'),
        'email': escape(email) if email else need('support e-mail address'),
        'phone': escape(phone) if phone else need('support phone number'),
    }


def _html(sections):
    out = []
    for i, (heading, blocks) in enumerate(sections, 1):
        out.append(f'<h2>{i}. {heading}</h2>')
        for b in blocks:
            out.append('<ul>' + ''.join(f'<li><p>{x}</p></li>' for x in b) + '</ul>' if isinstance(b, list) else f'<p>{b}</p>')
    return ''.join(out)


def _contact(f):
    return ('Contact and grievances', [f"ApnaGhar is operated by {f['entity']}, {f['address']}.",
                                       f"Customer support: {f['email']}, {f['phone']}. Complaints are handled as described in the <a href=\"/grievance-redressal\">Grievance Redressal Policy</a>."])


def documents(general):
    f = _facts(general)
    out = {}
    out['terms'] = ('The terms that apply when you use ApnaGhar.', [
        ('Introduction and acceptance of terms', [f"These terms form an agreement between you and {f['entity']}, which operates the ApnaGhar website and related services. ApnaGhar is an online platform that connects people who are looking for property (buyers and tenants) with owners, builders and developers.",
            'By creating an account you confirm, through the sign-up checkbox, that you accept these terms and the <a href="/privacy-policy">Privacy Policy</a>.']),
        ('User eligibility', ['You must be at least 18 years old and legally able to enter into a contract. A person registering for a company or firm confirms that they are authorised to act for it.']),
        ('Account registration', ['You can register with a mobile number or with an e-mail address. You choose an account type: Buyer / Tenant / Owner, or Builder / Developer. Builder accounts must give a company name. You must give accurate information and keep it up to date.']),
        ('E-mail and mobile verification', ['Mobile registration is verified with a one-time password (OTP) sent by SMS. E-mail registration is verified with an OTP sent to your e-mail address; a mobile number collected during e-mail registration is recorded as contact information and is not treated as verified. Verification confirms control of the number or address only. It does not verify your identity, ownership of any property, or any registration.']),
        ('Account security', ['Keep your password and OTPs confidential. ApnaGhar staff will not ask you for them. Tell us promptly if you believe your account has been used without permission. You are responsible for activity carried out through your account where it results from your failure to keep it secure.']),
        ('Responsibilities of buyers, tenants, owners and builders', [['Buyers and tenants must use contact details and enquiry tools only for genuine property requirements and must carry out their own verification before paying money or signing documents.',
            'Owners must own the property they list or be authorised to list it, and must keep price, availability and other details accurate.',
            'Builders and developers must also follow the <a href="/builder-policy">Builder &amp; Developer Policy</a> and all laws that apply to their projects.']]),
        ('Property listing requirements', ['Listings must follow the <a href="/listing-guidelines">Property Listing Guidelines</a>. Listings may be reviewed before and after they appear, and may be approved, rejected, blocked, edited for compliance or removed.']),
        ('Subscription plans and paid services', ['ApnaGhar offers a limited number of free contact views and free postings, and paid plans that provide benefits such as additional contact views, postings or promotion. The benefits, price, discount and validity period of a plan are those shown when you buy it. Plans end when their validity period ends. Unused benefits do not carry over unless the plan says so.']),
        ('Payment processing', ['Online payments are processed through the Razorpay payment gateway and are also subject to Razorpay\'s terms. A paid plan is activated after the payment is confirmed. Coupons and promotional offers are subject to their stated conditions.']),
        ('Refunds and cancellation', ['Refunds are governed by the <a href="/refund-policy">Refund Policy</a> and cancellations by the <a href="/cancellation-policy">Cancellation Policy</a>.']),
        ('Virtual property tours', ['You may request, reschedule or cancel a virtual tour or related appointment. A request is not confirmed until it is shown as confirmed. The owner or builder is responsible for what is shown during a tour. A virtual tour is not a substitute for a physical inspection.']),
        ('Recommendations and AI-assisted features', ['ApnaGhar may suggest properties based on information such as your city and searches, and may offer tools that use third-party artificial intelligence services to draft property or project descriptions. Suggestions and generated text may be incomplete or wrong. The person publishing a listing must check generated text before using it. Nothing suggested by an automated feature is professional advice.']),
        ('Prohibited activities', [['Posting false, misleading, unlawful, discriminatory, obscene or infringing content.', 'Impersonating another person or business.', 'Collecting other users\' data, sending spam or using contact details for unrelated marketing.',
            'Scraping, overloading, probing or interfering with the platform or its security.', 'Creating accounts to evade a block, or abusing free quotas, coupons or offers.']]),
        ('Fraudulent or misleading listings', ['Fraudulent, duplicate or misleading listings may be removed and the account blocked. We may preserve related records and report suspected offences to the competent authorities. Please report suspicious listings to customer support.']),
        ('Intellectual property', ['The ApnaGhar name, design and software belong to their respective owners and may not be copied without permission. You keep your rights in content you upload and give ApnaGhar a non-exclusive licence to host, display, resize and promote it for operating the platform. You confirm that you have the right to upload it.']),
        ('Third-party services', ['The platform relies on or links to services such as payment, SMS, e-mail, mapping and artificial intelligence providers. Their own terms apply to their services.']),
        ('Account suspension and termination', ['An account may be blocked temporarily or permanently, or deleted, for breach of these terms, suspected fraud or legal requirements. You may ask for your account to be deleted. Some records are retained where needed for legal, accounting, dispute or fraud-prevention purposes.']),
        ('Platform responsibilities and limitations', ['ApnaGhar provides a platform. Unless expressly stated for a particular service, it is not a party to a sale, lease or other transaction between users and does not own, develop or broker the listed properties. We aim to keep the service available and accurate but do not promise uninterrupted or error-free operation. See the <a href="/disclaimer">Disclaimer</a>. Nothing in these terms limits any liability or consumer right that cannot be limited under applicable law.']),
        ('Applicable law and dispute resolution', [f"These terms are governed by the laws of India. Subject to the rights of consumers to approach the appropriate consumer commission or authority, disputes are subject to the courts at {need('place of jurisdiction')}. {need('whether arbitration or another dispute resolution step applies')}"]),
        _contact(f),
        ('Changes to these terms', ['We may update these terms. The version number and effective date are shown on this page. Where a change is material we may ask you to accept the new version before continuing.']),
    ])
    out['privacy'] = ('How ApnaGhar handles personal data.', [
        ('Who we are', [f"{f['entity']}, {f['address']}, decides how and why personal data is processed on ApnaGhar. Privacy questions can be sent to {f['email']}."]),
        ('Personal data we process', [['Account data: full name, e-mail address, mobile number and country code, city, account type, company name and profile details or photo.', 'Property and project data: addresses, location, prices, descriptions, photographs, videos, brochures and documents you upload.',
            'Activity data: searches, recent and saved searches, saved or favourite properties and projects, items viewed, enquiries, contact requests and feedback.', 'Appointment data: virtual tour requests, offer appointments and their status.',
            'Payment data: plan purchased, amount, coupon used, payment status and Razorpay order and payment references.', 'Security data: login and authentication events, IP address, and browser or device information received with requests.', 'Location: the city you select and, only if you allow it in your browser, your device location.']]),
        ('Why we collect it and how we use it', [['To create and verify your account and keep it secure.', 'To publish listings and connect buyers and tenants with owners and builders.', 'To provide paid plans, process payments and keep accounts.', 'To arrange virtual tours and appointments.',
            'To send service messages, and marketing messages only where you have agreed to receive them.', 'To show relevant properties, measure how offers are used, prevent fraud and abuse, and meet legal duties.']]),
        ('Consent and other grounds', ['We process personal data on the basis of your consent given for the purposes described here, or another ground permitted by applicable law. Accepting these policies is separate from optional marketing or WhatsApp consent, which you can refuse without losing your account.']),
        ('When data is shared', [['With other users: details needed to respond to an enquiry or arrange a visit, and the information shown in your public listing. Contact details may be shown to users who are entitled to view them.', 'With service providers acting for us (listed below).', 'With authorities, courts or others where the law requires it, or to protect rights and safety.'], 'We do not state that we sell personal data. ' + need('confirm that personal data is not sold or shared for third-party advertising')]),
        ('Service providers', [['Razorpay, for payment processing. Payment instrument details are entered in Razorpay\'s checkout.', 'MSG91 or another configured SMS provider, to deliver mobile OTPs and messages.', 'The configured e-mail (SMTP) provider, to deliver OTPs and account e-mails.', 'Google Maps and OpenStreetMap based services, for maps and nearby connectivity.',
            'Google Firebase, for push notifications to the mobile app.', 'Artificial intelligence providers such as OpenAI or Anthropic, when an AI description feature is used; the property or project details entered for that purpose are sent to the provider.', need('hosting provider and the countries where data is stored')]]),
        ('Cookies and browser storage', ['See the <a href="/cookies-policy">Cookie Policy</a>.']),
        ('Data retention', [f"We keep personal data while your account is active and afterwards only as long as needed for legal, accounting, dispute and security purposes. Deleting an account first marks it as deleted so that it can be restored or retained as required. Retention periods: {need('retention periods for accounts, listings, payments and logs')}"]),
        ('Data security', ['Account passwords are stored as salted one-way hashes. One-time passwords are time-limited and attempts are restricted. Administrative access requires a signed-in staff account. No system is completely secure, and we cannot guarantee absolute security.']),
        ('Your rights', ['Subject to applicable law, you may ask for information about the personal data we process about you, ask us to correct or update it or erase it, withdraw consent, nominate a person to exercise your rights, and raise a grievance. You can edit much of your profile yourself.']),
        ('Account deletion and consent withdrawal', [f"You can ask for deletion of your account or withdraw consent by writing to {f['email']}. Withdrawal does not affect processing already carried out, and some features cannot work without certain data."]),
        ('Children', ['ApnaGhar accounts are meant for people aged 18 or above. Contact us if you believe a child\'s data has been provided.']),
        ('Grievances', [f"Privacy grievances: {need('name and designation of the grievance or data protection contact')}, {f['email']}. See the <a href=\"/grievance-redressal\">Grievance Redressal Policy</a>. Where the law provides, you may approach the Data Protection Board of India after using our grievance process."]),
        ('Changes to this policy', ['The version and effective date are shown on this page. We will give notice of material changes and ask for fresh consent where the law requires it.']),
    ])
    out['refund'] = ('When payments for ApnaGhar services may be refunded.', [
        ('Scope', ['This policy covers payments made to ApnaGhar for subscription plans and other paid services. It does not cover money paid between users, for example a booking amount, deposit or rent paid to an owner or builder.']),
        ('Subscription payments', [f"Refund eligibility for a purchased plan, including whether partly used benefits qualify: {need('approved refund eligibility rules and exclusions')}"]),
        ('Failed transactions', ['If a payment fails, the plan is not activated. If money has left your account for a failed transaction, banks and Razorpay normally reverse it under their own processes. Contact us if it is not returned.']),
        ('Duplicate payments', [f"If you were charged more than once for the same purchase, report it with both payment references. Handling of duplicate charges: {need('approved handling of duplicate payments')}"]),
        ('Payment debited but service not activated', ['Send us the Razorpay payment ID, order ID, date, amount and your registered contact. We will check the payment status and either activate the service or deal with the amount under this policy.']),
        ('How to request a refund', [f"Write to {f['email']} or call {f['phone']} with your account details, the plan, the Razorpay transaction references and the reason. Time limit for requests: {need('time limit for raising a refund request, if any')}"]),
        ('Processing', ['Requests are reviewed against the payment records. Approved refunds are made to the original payment method through Razorpay where possible. Refunds are not automatic: cancelling a subscription does not by itself return money.', f"Processing timeline: {need('approved refund processing timeline')}"]),
        ('Escalation', ['If you are not satisfied, use the <a href="/grievance-redressal">Grievance Redressal Policy</a>. This policy does not limit rights available to you under consumer protection law.']),
        _contact(f),
    ])
    out['cancellation'] = ('Cancelling plans, listings and virtual tours.', [
        ('Subscription plans', [f"Plans are bought for a stated validity period. To ask for cancellation of a running or scheduled plan, contact customer support. {need('confirm whether customers may cancel a plan and on what conditions')}"]),
        ('Renewals', ['Plans are bought individually and ApnaGhar does not currently renew them automatically. A new period requires a new purchase.']),
        ('Property listing withdrawal', ['You can remove your own property listing or mark it as sold or rented from your account. Copies already seen by others, enquiries already sent and records we must keep are not erased by withdrawal.']),
        ('Project listing cancellation', ['Builders and developers can remove their project listings from their account. Obligations already owed to buyers are not affected.']),
        ('Virtual tours and appointments', ['A virtual tour or appointment can be cancelled or rescheduled from your account while it has not taken place. Please give the other party as much notice as possible.']),
        ('Effect on purchased benefits', [f"A cancelled subscription loses its unused benefits. Whether benefits used for a withdrawn listing are restored: {need('approved rule on restoring used postings or views')}"]),
        ('Cancellation and refunds', ['Cancellation and refund are separate. A cancellation does not create a refund unless the <a href="/refund-policy">Refund Policy</a> or applicable law provides for it. No refund is issued automatically.']),
        _contact(f),
    ])
    out['cookies'] = ('Cookies and similar browser storage used by ApnaGhar.', [
        ('What these technologies are', ['Cookies are small files set by a website. Local storage and session storage keep information in your browser. Session storage is cleared when the browser tab is closed; local storage stays until it is removed.']),
        ('Essential storage and sign-in', ['The ApnaGhar website keeps your sign-in state in session storage (account identifier, name, mobile number, e-mail address, account type, city and free or paid quota counts). It also caches public site settings. Without this storage you cannot stay signed in. The customer website does not use its own cookie to keep you signed in.']),
        ('Preferences', ['Local storage keeps your language, light or dark theme, comparison list, recently viewed items and the last offer you opened. Session storage keeps your selected city and sign-in method, and cached nearby-place results are also kept in the browser.']),
        ('Offer measurement', ['A random identifier (offer_visitor) is kept in local storage to count views and clicks of offers on ApnaGhar. If you are signed in, your account identifier is sent with these events.']),
        ('Analytics and marketing cookies', ['At the time of this draft no third-party analytics or advertising tracker was found in the ApnaGhar website. ' + need('confirm that no analytics or marketing tool has been added')]),
        ('Third-party content', ['Pages that open Razorpay checkout, show Google Maps or embed videos, and scripts loaded from content delivery networks, are served by those providers, which may set their own cookies or collect technical data under their own policies.']),
        ('Managing your choices', ['You can delete cookies and site storage, or block them, in your browser settings. Logging out ends the signed-in session. Blocking essential storage will stop sign-in and some features from working.']),
        ('Retention', ['Session storage lasts until the tab is closed. Local storage items remain until you clear them or the website replaces them. ' + need('retention of any server-side records linked to the offer identifier')]),
        _contact(f),
    ])
    out['disclaimer'] = ('Important limits on the information shown on ApnaGhar.', [
        ('Information supplied by users', ['Listings, project details, photographs and descriptions are supplied by owners, builders, developers and other users. A review, approval or badge on ApnaGhar is not a guarantee that every detail is correct.']),
        ('Prices and availability', ['Prices, offers, area, availability and possession dates can change without notice and must be confirmed directly with the listing party.']),
        ('Ownership and documents', ['ApnaGhar does not certify title, ownership, encumbrances, approvals or the authenticity of documents. Inspect originals and obtain independent advice.']),
        ('Builder, project and RERA information', ['Project information, including any RERA registration number, is provided by the builder or developer. Check it on the official website of the relevant state Real Estate Regulatory Authority before relying on it.']),
        ('Recommendations and AI-generated content', ['Suggested properties and AI-assisted descriptions are automated and may be inaccurate. They are not valuation, investment or legal advice.']),
        ('Third-party links and services', ['Maps, distances, links and third-party services are provided for convenience and may be inaccurate or unavailable.']),
        ('Inspection and due diligence', ['Visit the property, verify the parties and obtain legal, financial and technical advice before paying money or signing any agreement.']),
        ('Liability', ['To the extent permitted by applicable law, ApnaGhar is not responsible for loss arising from reliance on user-supplied information or from dealings between users. This does not exclude liability for our own wrongful acts, or any consumer right or liability that cannot be excluded by law.']),
        _contact(f),
    ])
    out['listing_guidelines'] = ('Rules for posting residential and commercial property.', [
        ('Accurate details', ['Describe the property truthfully: type, configuration, area and unit, floor, furnishing, age, amenities, availability and any important restriction.']),
        ('Ownership or authorisation', ['List only property you own or are authorised to market. Keep proof available and provide it when asked.']),
        ('Genuine images', ['Use real photographs of the property. Do not use images of another property or images you have no right to use. Label artist impressions and renders.']),
        ('Pricing', ['Show the actual asking price or rent. Disclose significant additional charges. Do not use a false price to attract enquiries.']),
        ('Location and category', ['Give the correct city, locality and address, and choose the correct residential or commercial category and sale or rent purpose.']),
        ('Duplicates and misleading advertising', ['Post a property once. Do not repost to push a listing up, and do not make claims about returns, approvals or availability that you cannot support.']),
        ('Prohibited content', ['No unlawful, discriminatory, obscene or infringing content, no unrelated advertising, and no personal data of others without permission.']),
        ('Moderation', ['A listing may be pending or under review before it is approved. It may be rejected, blocked or removed, and changes may be reviewed again.']),
        ('Reporting and removal', [f"Report a suspicious listing to {f['email']}. We may remove listings that breach these guidelines or on a lawful request. Remove or update your listing once the property is sold, rented or no longer available."]),
        _contact(f),
    ])
    out['builder_policy'] = ('Additional rules for builders and developers.', [
        ('Registration and company information', ['Register with the Builder / Developer account type and give your correct company name and contact details. The person registering must be authorised to act for the company.']),
        ('Project details and documents', ['Provide accurate project name, location, configurations, areas, timelines and supporting documents or brochures that you are entitled to publish.']),
        ('RERA registration', ['Where the Real Estate (Regulation and Development) Act, 2016 or the applicable state rules require a project or promoter to be registered, do not advertise or market the project on ApnaGhar before registration, and show the registration number and the authority\'s website with the advertisement. Where you claim an exemption, be ready to show its basis.']),
        ('Images, brochures and amenities', ['Distinguish artist impressions from photographs. List only amenities that are provided or committed in the approved plans.']),
        ('Construction status and pricing', ['State the true construction status and expected possession date. Show prices transparently, including major additional charges and offer conditions, and keep them current.']),
        ('Customer enquiries', ['Respond honestly, use enquiry data only for the enquiry and as permitted by law, and protect it.']),
        ('Misleading claims', ['Unsupported claims about approvals, returns, discounts, availability or delivery are not allowed.']),
        ('Approval and suspension', ['Projects are subject to review and may be approved, rejected, unpublished, blocked or removed. Accounts may be suspended for breaches or on credible complaints.']),
        _contact(f),
    ])
    out['safety'] = ('Practical steps to stay safe. They reduce risk but cannot guarantee a fraud-free transaction.', [
        ('Verify ownership', ['Confirm who owns the property and whether the person you are dealing with is authorised.']),
        ('Inspect original documents', ['See original title and identity documents and have them checked by a lawyer. Visit the property in person.']),
        ('Be careful with advance payments', ['Do not pay a token, visit fee or deposit to someone you have not verified, or because you are pressed for time. Be suspicious of prices far below the market.']),
        ('Protect your account', ['Never share OTPs, passwords, UPI PINs or card details with anyone, including a person claiming to be from ApnaGhar. Receiving money never requires your UPI PIN.']),
        ('Use trusted payment channels', ['Pay for ApnaGhar plans only through the checkout on ApnaGhar. For property payments use traceable banking channels and take written receipts and agreements.']),
        ('Check builders and projects', ['Verify RERA registration on the state authority\'s website and review the approved plans and the builder\'s record.']),
        ('Protect personal information', ['Share only what is necessary. Do not send identity documents to unverified people.']),
        ('Report fraud', [f"Report suspicious listings or users to {f['email']} or {f['phone']}. For online financial fraud, also contact your bank immediately and report it at cybercrime.gov.in or the national cyber crime helpline 1930."]),
    ])
    out['grievance'] = ('How to complain and what happens next.', [
        ('How to submit a complaint', [f"Write to {f['email']}, call {f['phone']}, or use the contact and feedback options on the website. Include your name, registered contact, what happened, the listing, payment or account concerned and any evidence."]),
        ('Categories', [['Account and sign-in', 'Property or project listings, including fraud and intellectual property complaints', 'Payments, plans and refunds', 'Privacy and personal data', 'Virtual tours and appointments', 'Conduct of a user', 'Other']]),
        ('Grievance officer', [f"Name: {need('grievance officer name')}. Designation: {need('grievance officer designation')}. E-mail: {need('grievance officer e-mail')}. Address: {f['address']}."]),
        ('Reference number', [f"Each complaint should be given a reference number, which you should quote in follow-ups. {need('confirm how reference numbers are issued, e.g. by e-mail reply')}"]),
        ('Timelines', [f"Acknowledgement within: {need('approved acknowledgement time, meeting the legal maximum that applies')}. Resolution within: {need('approved resolution time, meeting the legal maximum that applies')}. Shorter statutory timelines apply to some kinds of complaint, such as certain unlawful content."]),
        ('Handling and escalation', [f"The complaint is recorded, reviewed and answered with reasons. We may ask for more information. If you are not satisfied, escalate to {need('escalation contact')}. You may also approach the authority competent for your matter, for example a consumer commission, the National Consumer Helpline, the Grievance Appellate Committee for intermediary matters, the relevant state RERA, or the Data Protection Board of India where applicable."]),
        ('Privacy, payment and listing complaints', ['Privacy complaints are also covered by the <a href="/privacy-policy">Privacy Policy</a>. For payment complaints give the Razorpay payment and order IDs (see the <a href="/refund-policy">Refund Policy</a>). For listing complaints give the listing link and the reason; a listing may be restricted while it is examined.']),
    ])
    out['about'] = ('About the ApnaGhar property platform.', [
        ('About ApnaGhar', ['ApnaGhar is an online real estate platform where buyers, tenants, property owners, builders and developers can find each other and communicate directly.']),
        ('Our mission', ['To make finding and offering property simpler and more transparent through easy-to-use digital tools.']),
        ('Our vision', ['A property marketplace in which people can make informed decisions with clear information and direct connections.']),
        ('What you can do', [['Search residential and commercial property for sale or rent, and explore builder projects.', 'Save, compare and revisit properties.', 'Send enquiries and arrange virtual tours.', 'See nearby connectivity and map locations.', 'Post properties and projects, and buy plans for additional benefits.']]),
        ('Buyers and tenants', ['Search by city and preferences, shortlist options and contact the listing party.']),
        ('Owners', ['List a property with photographs and details, manage it from your account and receive enquiries.']),
        ('Builders and developers', ['Present projects with details, images and brochures and receive customer enquiries.']),
        ('Technology', ['The platform provides search and filters, map-based discovery, recommendations and AI-assisted description drafting, in English, Marathi and Hindi interface languages.']),
        ('Customer support', [f"Reach us at {f['email']} or {f['phone']}. {need('confirm the company details to be shown on this page: ' + 'legal name and address')}", f"{f['entity']}, {f['address']}."]),
    ])
    return {k: (description, _html(sections)) for k, (description, sections) in out.items()}


def faqs(general):
    f = _facts(general)
    return [
        ('General Information', 'What is ApnaGhar?', 'ApnaGhar is an online real estate platform that connects buyers and tenants with property owners, builders and developers.'),
        ('Account Registration', 'How do I create an account?', 'Choose Mobile Sign Up or Email Sign Up, select your account type, enter your details, accept the Terms &amp; Conditions and Privacy Policy, and verify the one-time password.'),
        ('Email and Mobile Login', 'How can I sign in?', 'You can sign in with your mobile number and a one-time password, or with your e-mail address and password where these options are enabled.'),
        ('Property Search', 'How do I search for property?', 'Choose a city and purpose, then use the search box and filters. You can save and compare listings.'),
        ('Property Posting', 'How do I post a property?', 'Sign in, choose Post Property and enter the details, photographs and location. Listings may be reviewed before they appear.'),
        ('Buyers and Tenants', 'How do I contact an owner or builder?', 'Open the listing and use the enquiry or contact option. Viewing contact details may use your free or paid view quota.'),
        ('Owners', 'How do I update or remove my listing?', 'Open My Properties in your account to edit the listing, change its status or delete it.'),
        ('Builders and Developers', 'How do I list a project?', 'Register as Builder / Developer, then choose Post Project and add project details, images and documents. RERA requirements apply where relevant.'),
        ('Subscription Plans', 'Do plans renew automatically?', 'No. A plan is valid for the period shown when you buy it and a new period requires a new purchase.'),
        ('Payments and Refunds', 'How do I ask for a refund?', f"Write to {f['email']} with your Razorpay payment reference. Eligibility and timelines are set out in the Refund Policy."),
        ('Virtual Tours', 'Can I reschedule or cancel a virtual tour?', 'Yes, from your account, while the tour has not taken place.'),
        ('Privacy and Security', 'Will ApnaGhar ask for my OTP or password?', 'No. Never share a one-time password, password or payment PIN with anyone.'),
        ('Customer Support', 'How do I contact customer support?', f"E-mail {f['email']} or call {f['phone']}."),
    ]
