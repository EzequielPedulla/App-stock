import tkinter as tk
import ttkbootstrap as ttk


class ScrollableFrame(tk.Frame):
    """Contenedor con scroll vertical y, si hace falta, horizontal. Si el
    contenido no entra en la ventana (monitor chico, ventana achicada), se
    puede llegar a todo con las barras o la rueda del mouse (con Shift para
    ir de costado), en vez de quedar cortado sin forma de alcanzarlo.

    El contenido real va dentro de `self.interior` (un Frame normal).
    """

    def __init__(self, parent, bg="white"):
        super().__init__(parent, bg=bg)

        self._canvas = tk.Canvas(self, bg=bg, highlightthickness=0)
        self._vbar = ttk.Scrollbar(
            self, orient="vertical", command=self._canvas.yview)
        self._hbar = ttk.Scrollbar(
            self, orient="horizontal", command=self._canvas.xview)
        self.interior = tk.Frame(self._canvas, bg=bg)

        self._window = self._canvas.create_window(
            (0, 0), window=self.interior, anchor="nw")
        self._canvas.configure(yscrollcommand=self._vbar.set,
                               xscrollcommand=self._hbar.set)

        self.interior.bind("<Configure>", self._on_interior_configure)
        self._canvas.bind("<Configure>", self._on_canvas_configure)

        # La barra horizontal va abajo y solo se muestra si hace falta
        self._vbar.pack(side="right", fill="y")
        self._hbar_visible = False
        self._canvas.pack(side="left", fill="both", expand=True)

        # Scroll con la rueda del mouse, solo mientras el mouse está sobre
        # esta pestaña (no global: no tiene que afectar a las otras).
        self._canvas.bind("<Enter>", self._bind_mousewheel)
        self._canvas.bind("<Leave>", self._unbind_mousewheel)

    def _actualizar_ancho(self) -> None:
        """El contenido ocupa todo el ancho de la ventana; si necesita más
        que eso (pantalla chica), se hace más ancho y aparece el scroll
        horizontal."""
        ancho_ventana = self._canvas.winfo_width()
        ancho_necesario = self.interior.winfo_reqwidth()
        self._canvas.itemconfig(
            self._window, width=max(ancho_ventana, ancho_necesario))
        necesita = ancho_necesario > ancho_ventana + 2
        if necesita and not self._hbar_visible:
            self._hbar.pack(side="bottom", fill="x", before=self._canvas)
            self._hbar_visible = True
        elif not necesita and self._hbar_visible:
            self._hbar.pack_forget()
            self._hbar_visible = False

    def _on_interior_configure(self, event) -> None:
        self._canvas.configure(scrollregion=self._canvas.bbox("all"))
        self._actualizar_ancho()

    def _on_canvas_configure(self, event) -> None:
        self._actualizar_ancho()

    def _bind_mousewheel(self, event) -> None:
        self._canvas.bind_all("<MouseWheel>", self._on_mousewheel)
        self._canvas.bind_all("<Shift-MouseWheel>", self._on_shift_wheel)

    def _unbind_mousewheel(self, event) -> None:
        self._canvas.unbind_all("<MouseWheel>")
        self._canvas.unbind_all("<Shift-MouseWheel>")

    def _on_mousewheel(self, event) -> None:
        self._canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _on_shift_wheel(self, event) -> None:
        if self._hbar_visible:
            self._canvas.xview_scroll(int(-1 * (event.delta / 120)) * 3, "units")
