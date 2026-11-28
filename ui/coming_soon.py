"""Static previews for future cloud-assisted features."""
import customtkinter as ctk


class ComingSoonScreen(ctk.CTkFrame):
    feature_name = "Feature"
    description = ""

    def __init__(self, master, db=None):
        super().__init__(master, fg_color="transparent")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        card = ctk.CTkFrame(self, corner_radius=16)
        card.grid(row=0, column=0, padx=40, pady=40)
        ctk.CTkLabel(card, text=self.feature_name,
                     font=ctk.CTkFont(size=28, weight="bold")).pack(padx=55, pady=(40, 8))
        ctk.CTkLabel(card, text="COMING SOON", text_color="#00A77E",
                     font=ctk.CTkFont(size=12, weight="bold")).pack()
        ctk.CTkLabel(card, text=self.description, wraplength=560, justify="center",
                     font=ctk.CTkFont(size=14)).pack(padx=45, pady=(20, 40))


class AIAssistantScreen(ComingSoonScreen):
    feature_name = "AI Business Assistant"
    description = ("Ask what is happening in the laboratory or dental practice, "
                   "identify trends, and generate management reports automatically.")


class WhatsAppScreen(ComingSoonScreen):
    feature_name = "WhatsApp Integration"
    description = ("Send approved appointment reminders, result-ready notices, "
                   "receipts, and recall messages through the KODATA cloud API.")
