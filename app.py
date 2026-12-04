import tkinter as tk
import db
import ui


class PantryPulseApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.minsize(1060, 680)
        self.title("PantryPulse — Sign In")
        self.geometry("1260x780")
        self.configure(bg=ui.PAGE_BG)

        self.current_user = None
        self.data = {"suppliers": [], "products": [], "movements": []}
        self._active_view = None

        ui.apply_styles(self)
        self.prepare_database()
        self.show_auth_screen()

    def prepare_database(self):
        try:
            db.init_db()
            db.seed_sample_data()
            self.db_ready = True
            self.db_error = ""
        except db.TrackerError as err:
            self.db_ready = False
            self.db_error = str(err)

    def _set_view(self, view_cls):
        if hasattr(self._active_view, "cleanup"):
            self._active_view.cleanup()
        for w in self.winfo_children():
            w.destroy()
        self.grid_columnconfigure(0, weight=1, minsize=0)
        self.grid_rowconfigure(0, weight=1)
        self._active_view = view_cls(self, self)
        self._active_view.grid(row=0, column=0, sticky="nsew")

    def show_auth_screen(self):
        self.current_user = None
        self.data = {"suppliers": [], "products": [], "movements": []}
        self.title("PantryPulse — Sign In")
        self.configure(bg=ui.PAGE_BG)
        self._set_view(ui.AuthView)

    def on_authenticated(self, user):
        self.current_user = user
        self.title("PantryPulse — Snacks & Beverages Inventory")
        self.configure(bg=ui.PAGE_BG)
        self._set_view(ui.DashboardView)

    def refresh_data(self, flash_msg=None, flash_kind="success"):
        if isinstance(self._active_view, ui.DashboardView):
            self._active_view.refresh_data(flash_msg=flash_msg, flash_kind=flash_kind)


if __name__ == "__main__":
    PantryPulseApp().mainloop()