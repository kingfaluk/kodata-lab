"""Runtime localization for the complete Lab/Dentistry widget tree."""
from ui import prefs

LANGUAGE_NAMES = {
    "en": "English", "sw": "Kiswahili", "fr": "Français",
    "lg": "Luganda", "ar": "العربية", "so": "Soomaali",
    "am": "አማርኛ", "ti": "ትግርኛ", "ln": "Lingála",
    "ach": "Acholi", "teo": "Ateso", "xog": "Lusoga",
    "nyn": "Runyankole", "rw": "Kinyarwanda",
}

EN = {
    "Dashboard": "Dashboard", "Patients": "Patients", "Test Orders": "Test Orders",
    "Dentistry": "Dentistry", "Results": "Results", "Payments": "Payments",
    "Reports": "Reports", "Accounting": "Accounting", "Catalogue": "Catalogue",
    "Staff": "Staff", "Settings": "Settings", "AI Assistant": "AI Assistant",
    "Payroll": "Payroll", "Employees": "Employees", "Gross Payroll": "Gross Payroll",
    "Deductions": "Deductions", "Net Payroll": "Net Payroll", "Run Payroll": "Run Payroll",
    "WhatsApp": "WhatsApp", "Log Out": "Log Out", "Language": "Language",
    "Total Patients": "Total Patients", "Orders Today": "Orders Today",
    "Pending Results": "Pending Results", "Revenue Today": "Revenue Today",
    "Low Stock Items": "Low Stock Items", "New Patient": "New Patient",
    "New Order": "New Order", "Enter Results": "Enter Results",
    "Recent Orders": "Recent Orders", "Low Stock Alerts": "Low Stock Alerts",
    "View All": "View All", "Manage": "Manage", "Search": "Search",
    "Save": "Save", "Cancel": "Cancel", "Delete": "Delete", "Edit": "Edit",
    "Add": "Add", "Refresh": "Refresh", "From": "From", "To": "To",
    "Date": "Date", "Patient": "Patient", "Status": "Status", "Amount": "Amount",
    "Username": "Username", "Password": "Password", "Role": "Role",
    "Tests": "Tests", "Categories": "Categories", "Inventory Items": "Inventory Items",
    "Inventory History": "Inventory History", "Inventory Movement History": "Inventory Movement History",
    "Product": "Product", "Item": "Item", "Quantity": "Quantity",
    "Balance": "Balance", "Movement": "Movement", "Recorded By": "Recorded By",
    "Organization": "Organization", "License": "License", "Preferences": "Preferences",
    "Security": "Security", "Report": "Report", "Modules": "Modules",
    "Backup": "Backup", "Database Backup": "Database Backup",
    "Enable scheduled backups": "Enable scheduled backups", "Schedule": "Schedule",
    "Destination folder": "Destination folder", "Choose Folder": "Choose Folder",
    "Save Schedule": "Save Schedule", "Backup Now": "Backup Now",
    "Financial Summary": "Financial Summary", "Performance Report": "Performance Report",
    "Revenue": "Revenue", "Cost": "Cost", "Profit": "Profit", "Loss": "Loss",
    "Staff / Seller Performance": "Staff / Seller Performance",
}

SW = {
    "Dashboard": "Dashibodi", "Patients": "Wagonjwa", "Test Orders": "Maagizo ya Vipimo",
    "Dentistry": "Meno", "Results": "Matokeo", "Payments": "Malipo",
    "Reports": "Ripoti", "Accounting": "Uhasibu", "Catalogue": "Orodha",
    "Staff": "Wafanyakazi", "Settings": "Mipangilio", "AI Assistant": "Msaidizi wa AI",
    "Payroll": "Mishahara", "Employees": "Wafanyakazi", "Gross Payroll": "Jumla ya Mishahara",
    "Deductions": "Makato", "Net Payroll": "Mishahara Halisi", "Run Payroll": "Endesha Mishahara",
    "WhatsApp": "WhatsApp", "Log Out": "Toka", "Language": "Lugha",
    "Total Patients": "Wagonjwa Wote", "Orders Today": "Maagizo ya Leo",
    "Pending Results": "Matokeo Yanayosubiri", "Revenue Today": "Mapato ya Leo",
    "Low Stock Items": "Bidhaa Zilizopungua", "New Patient": "Mgonjwa Mpya",
    "New Order": "Agizo Jipya", "Enter Results": "Weka Matokeo",
    "Recent Orders": "Maagizo ya Karibuni", "Low Stock Alerts": "Tahadhari za Stoo",
    "View All": "Tazama Zote", "Manage": "Simamia", "Search": "Tafuta",
    "Save": "Hifadhi", "Cancel": "Ghairi", "Delete": "Futa", "Edit": "Hariri",
    "Add": "Ongeza", "Refresh": "Onyesha Upya", "From": "Kuanzia", "To": "Hadi",
    "Date": "Tarehe", "Patient": "Mgonjwa", "Status": "Hali", "Amount": "Kiasi",
    "Username": "Jina la mtumiaji", "Password": "Nenosiri", "Role": "Jukumu",
    "Tests": "Vipimo", "Categories": "Makundi", "Inventory Items": "Bidhaa za Stoo",
    "Inventory History": "Historia ya Stoo", "Inventory Movement History": "Historia ya Mabadiliko ya Stoo",
    "Product": "Bidhaa", "Item": "Kitu", "Quantity": "Kiasi", "Balance": "Salio",
    "Movement": "Mabadiliko", "Recorded By": "Aliyeandika",
    "Organization": "Shirika", "License": "Leseni", "Preferences": "Mapendeleo",
    "Security": "Usalama", "Report": "Ripoti", "Modules": "Moduli", "Backup": "Nakala",
    "Database Backup": "Nakala ya Hifadhidata", "Enable scheduled backups": "Washa nakala zilizopangwa",
    "Schedule": "Ratiba", "Destination folder": "Folda ya kuhifadhi",
    "Choose Folder": "Chagua Folda", "Save Schedule": "Hifadhi Ratiba", "Backup Now": "Hifadhi Sasa",
    "Financial Summary": "Muhtasari wa Fedha", "Performance Report": "Ripoti ya Utendaji",
    "Revenue": "Mapato", "Cost": "Gharama", "Profit": "Faida", "Loss": "Hasara",
    "Staff / Seller Performance": "Utendaji wa Wafanyakazi",
}

FR = {
    "Dashboard": "Tableau de bord", "Patients": "Patients", "Test Orders": "Demandes d’analyses",
    "Dentistry": "Dentisterie", "Results": "Résultats", "Payments": "Paiements",
    "Reports": "Rapports", "Accounting": "Comptabilité", "Catalogue": "Catalogue",
    "Staff": "Personnel", "Settings": "Paramètres", "AI Assistant": "Assistant IA",
    "Log Out": "Déconnexion", "Language": "Langue", "Search": "Rechercher",
    "Save": "Enregistrer", "Cancel": "Annuler", "Delete": "Supprimer", "Edit": "Modifier",
    "Add": "Ajouter", "Refresh": "Actualiser", "Date": "Date", "Patient": "Patient",
    "Status": "Statut", "Amount": "Montant", "Tests": "Analyses", "Categories": "Catégories",
    "Inventory Items": "Articles en stock", "Inventory History": "Historique du stock",
    "Quantity": "Quantité", "Balance": "Solde", "Organization": "Organisation",
    "License": "Licence", "Preferences": "Préférences", "Security": "Sécurité",
    "Backup": "Sauvegarde", "Database Backup": "Sauvegarde de la base de données",
    "Schedule": "Planification", "Choose Folder": "Choisir un dossier",
    "Save Schedule": "Enregistrer", "Backup Now": "Sauvegarder maintenant",
    "Revenue": "Revenu", "Cost": "Coût", "Profit": "Bénéfice", "Loss": "Perte",
}

LG = {
    "Dashboard": "Entandikwa", "Patients": "Abalwadde", "Test Orders": "Ebiragiro by’Okukebera",
    "Dentistry": "Amannyo", "Results": "Ebivudde mu Kukebera", "Payments": "Okusasula",
    "Reports": "Alipoota", "Accounting": "Eby’ensimbi", "Catalogue": "Olukalala",
    "Staff": "Abakozi", "Settings": "Enteekateeka", "Log Out": "Fuluma",
    "Language": "Olulimi", "Search": "Noonya", "Save": "Tereka", "Cancel": "Sazaamu",
    "Delete": "Gyawo", "Edit": "Kyusa", "Add": "Gatta", "Refresh": "Ddamu",
    "Patient": "Omulwadde", "Status": "Embeera", "Amount": "Omuwendo",
    "Tests": "Okukebera", "Categories": "Emitendera", "Inventory Items": "Ebintu mu Sitowa",
    "Inventory History": "Ebyafaayo bya Sitowa", "Quantity": "Obungi", "Balance": "Ebisigadde",
    "License": "Layisinsi", "Backup": "Kopi y’Ebiwandiiko", "Revenue": "Enyingiza",
    "Cost": "Ensaasaanya", "Profit": "Amagoba", "Loss": "Okufiirwa",
}

AR = {
    "Dashboard": "لوحة التحكم", "Patients": "المرضى", "Test Orders": "طلبات الفحوصات",
    "Dentistry": "طب الأسنان", "Results": "النتائج", "Payments": "المدفوعات",
    "Reports": "التقارير", "Accounting": "المحاسبة", "Catalogue": "الدليل",
    "Staff": "الموظفون", "Settings": "الإعدادات", "AI Assistant": "مساعد الذكاء الاصطناعي",
    "Log Out": "تسجيل الخروج", "Language": "اللغة", "Search": "بحث",
    "Save": "حفظ", "Cancel": "إلغاء", "Delete": "حذف", "Edit": "تعديل",
    "Add": "إضافة", "Refresh": "تحديث", "Date": "التاريخ", "Patient": "المريض",
    "Status": "الحالة", "Amount": "المبلغ", "Tests": "الفحوصات", "Categories": "الفئات",
    "Inventory Items": "مواد المخزون", "Inventory History": "سجل المخزون",
    "Quantity": "الكمية", "Balance": "الرصيد", "License": "الترخيص",
    "Backup": "النسخ الاحتياطي", "Revenue": "الإيرادات", "Cost": "التكلفة",
    "Profit": "الربح", "Loss": "الخسارة",
}

SO = {
    "Dashboard": "Bogga Guud", "Patients": "Bukaannada", "Test Orders": "Dalabyada Baaritaanka",
    "Dentistry": "Ilkaha", "Results": "Natiijooyinka", "Payments": "Lacag-bixinta",
    "Reports": "Warbixinnada", "Accounting": "Xisaabaadka", "Catalogue": "Liiska",
    "Staff": "Shaqaalaha", "Settings": "Dejinta", "Log Out": "Ka bax",
    "Language": "Luqadda", "Search": "Raadi", "Save": "Kaydi", "Cancel": "Jooji",
    "Delete": "Tirtir", "Edit": "Wax ka beddel", "Add": "Ku dar", "Refresh": "Cusboonaysii",
    "Patient": "Bukaan", "Status": "Xaalad", "Amount": "Qaddar", "Tests": "Baaritaanno",
    "Inventory Items": "Alaabta Kaydka", "Inventory History": "Taariikhda Kaydka",
    "Quantity": "Tirada", "Balance": "Haraaga", "License": "Ruqsad",
    "Backup": "Kayd-nuqul", "Revenue": "Dakhliga", "Cost": "Kharash", "Profit": "Faa’iido",
    "Loss": "Khasaare",
}

# Full-screen terms used by cards, filters and common actions.  Keeping these
# here (instead of translating only sidebar keys) lets ``localize_tree`` update
# every visible Lab/Dentistry screen when the user changes language.
EN.update({
    "Total Orders": "Total Orders", "Pending": "Pending", "Collected": "Collected",
    "Completed": "Completed", "Cancelled": "Cancelled", "FILTER": "FILTER",
    "All": "All", "Today": "Today", "Male": "Male", "Female": "Female",
    "Total Staff": "Total Staff", "Awaiting": "Awaiting", "Total": "Total",
    "Collected Revenue": "Collected Revenue", "Unpaid Orders": "Unpaid Orders",
    "Partial Balances": "Partial Balances", "Grand Total": "Grand Total",
    "Total Billed (Orders)": "Total Billed (Orders)",
    "Cash Collected (Period)": "Cash Collected (Period)",
    "Outstanding Balances": "Outstanding Balances",
    "Lab Revenue (Period)": "Lab Revenue (Period)",
    "Dentistry Revenue (Period)": "Dentistry Revenue (Period)",
    "Combined Revenue": "Combined Revenue", "Services Performed": "Services Performed",
    "Light Mode": "Light Mode", "Dark Mode": "Dark Mode",
})
SW.update({
    "Total Orders": "Maagizo Yote", "Pending": "Yanayosubiri",
    "Collected": "Yaliyokusanywa", "Completed": "Yaliyokamilika",
    "Cancelled": "Yaliyoghairiwa", "FILTER": "CHUJA", "All": "Yote",
    "Today": "Leo", "Male": "Wanaume", "Female": "Wanawake",
    "Total Staff": "Wafanyakazi Wote", "Awaiting": "Yanayosubiri",
    "Total": "Jumla", "Collected Revenue": "Mapato Yaliyokusanywa",
    "Unpaid Orders": "Maagizo Yasiyolipwa", "Partial Balances": "Salio za Sehemu",
    "Grand Total": "Jumla Kuu", "Total Billed (Orders)": "Jumla Iliyotozwa",
    "Cash Collected (Period)": "Fedha Zilizokusanywa",
    "Outstanding Balances": "Salio Linalodaiwa",
    "Lab Revenue (Period)": "Mapato ya Maabara",
    "Dentistry Revenue (Period)": "Mapato ya Meno",
    "Combined Revenue": "Mapato Yote", "Services Performed": "Huduma Zilizofanywa",
    "Light Mode": "Mandhari Angavu", "Dark Mode": "Mandhari Meusi",
})
FR.update({
    "Total Orders": "Total des demandes", "Pending": "En attente",
    "Collected": "Collecté", "Completed": "Terminé", "Cancelled": "Annulé",
    "FILTER": "FILTRE", "All": "Tous", "Today": "Aujourd’hui",
    "Male": "Hommes", "Female": "Femmes", "Total Staff": "Personnel total",
    "Awaiting": "En attente", "Total": "Total", "Light Mode": "Mode clair",
    "Dark Mode": "Mode sombre",
})
LG.update({
    "Total Orders": "Ebiragiro Byonna", "Pending": "Birindirira",
    "Collected": "Bikunganyiziddwa", "Completed": "Biwedde",
    "Cancelled": "Bisaziddwamu", "FILTER": "SENGEKA", "All": "Byonna",
    "Today": "Leero", "Male": "Abasajja", "Female": "Abakazi",
    "Total Staff": "Abakozi Bonna", "Awaiting": "Birindirira",
    "Total": "Omugatte", "Light Mode": "Ekitangaala", "Dark Mode": "Ekizikiza",
})
AR.update({
    "Total Orders": "إجمالي الطلبات", "Pending": "قيد الانتظار",
    "Collected": "تم الجمع", "Completed": "مكتمل", "Cancelled": "ملغى",
    "FILTER": "تصفية", "All": "الكل", "Today": "اليوم",
    "Male": "ذكور", "Female": "إناث", "Total Staff": "إجمالي الموظفين",
    "Awaiting": "قيد الانتظار", "Total": "الإجمالي",
    "Light Mode": "الوضع الفاتح", "Dark Mode": "الوضع الداكن",
})
SO.update({
    "Total Orders": "Dalabyada oo Dhan", "Pending": "Sugaya",
    "Collected": "La Ururiyey", "Completed": "Dhammaystiran",
    "Cancelled": "La Joojiyey", "FILTER": "SHAANDHEE", "All": "Dhammaan",
    "Today": "Maanta", "Male": "Rag", "Female": "Dumar",
    "Total Staff": "Shaqaalaha oo Dhan", "Awaiting": "Sugaya",
    "Total": "Wadarta", "Light Mode": "Muuqaal Iftiin",
    "Dark Mode": "Muuqaal Mugdi",
})

CATALOGUES = {"en": EN, "sw": SW, "fr": FR, "lg": LG, "ar": AR, "so": SO}


def get_language():
    code = prefs.get_language()
    return code if code in LANGUAGE_NAMES else "en"


def set_language(code):
    prefs.set_language(code if code in LANGUAGE_NAMES else "en")


def translate(text):
    if not isinstance(text, str) or not text:
        return text
    catalogue = CATALOGUES.get(get_language(), EN)
    stripped = text.strip()
    translated = catalogue.get(stripped)
    if translated:
        return text.replace(stripped, translated)
    # Translate reusable words inside longer headings/buttons.
    result = text
    for source in sorted(catalogue, key=len, reverse=True):
        if len(source) >= 4 and source in result:
            result = result.replace(source, catalogue[source])
    return result


def localize_tree(widget):
    """Translate standard Tk/ttk/CTk text and table headings recursively."""
    try:
        if not hasattr(widget, "_i18n_source_text"):
            current = widget.cget("text")
            widget._i18n_source_text = current
        widget.configure(text=translate(widget._i18n_source_text))
    except Exception:
        pass
    try:
        columns = widget.cget("columns")
        for column in columns:
            source = getattr(widget, "_i18n_headings", {}).get(column)
            if source is None:
                source = widget.heading(column, "text")
                headings = getattr(widget, "_i18n_headings", {})
                headings[column] = source
                widget._i18n_headings = headings
            widget.heading(column, text=translate(source))
    except Exception:
        pass
    try:
        for child in widget.winfo_children():
            localize_tree(child)
    except Exception:
        pass
