# ============================================================
# WingLabs Studio — Interface Gráfica Unificada Estilo OpenRocket
# TCC — Otimizador 2D & Gerador 3D de Asas NACA
# Layout e Usabilidade inspirados no OpenRocket / WCAG 2.1 AA
# ============================================================

from __future__ import annotations

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from mpl_toolkits.mplot3d import Axes3D  # noqa: F401

from winglabs.aero import optimizer
from winglabs.aero import xfoil_engine as engine
from winglabs.core import environment as env
from winglabs.core import pipeline


# ============================================================
# PALETA DE CORES & TIPOGRAFIA (DARK AEROSPACE CAD / WCAG 2.1 AA)
# Relação de contraste texto/fundo >= 4.5:1 (Normal) e >= 3.0:1 (Grande)
# ============================================================

COR = {
    # Fundos principais (Dark Aerospace CAD)
    "bg":           "#0D1117",  # Fundo principal da aplicação
    "toolbar":      "#131922",  # Barra de ferramentas e divisórias
    "surface":      "#18202C",  # Áreas de trabalho, gráficos e tabelas
    "panel":        "#1E2836",  # Cartões, cabeçalhos e abas
    "card_hover":   "#243142",  # Hover sutil em cartões e botões secundários
    "azul_soft":    "#172C40",  # Fundo sutil de seleção
    "borda":        "#2A3648",  # Contornos e separadores
    "borda_forte":  "#3B4D66",  # Bordas focadas / ativas

    # Cores de destaque e controles (alto contraste WCAG AA)
    "azul_primary": "#38BDF8",  # Azul ciano primário
    "azul_hover":   "#0EA5E9",  # Hover azul
    "azul_focus":   "#38BDF8",  # Anel de foco para acessibilidade
    "azul_dim":     "#1D4E6B",  # Azul atenuado

    "verde":        "#34D399",  # Sucesso / Status OK
    "amarelo":      "#FBBF24",  # Aviso / Atenção
    "vermelho":     "#F87171",  # Erro / Alerta
    "laranja":      "#FB923C",  # Destaque secundário

    # Tipografia (Acessibilidade WCAG AA >= 4.5:1)
    "texto":        "#F1F5F9",  # Texto principal claro
    "texto_sec":    "#B0BECF",  # Texto secundário legível
    "texto_dim":    "#8E9AAF",  # Texto atenuado acessível sobre #18202C/#1E2836
    "texto_inv":    "#0D1117",  # Texto escuro para botões claros/primários
}

FONTE = {
    "brand":      ("Segoe UI", 12, "bold"),
    "sub":        ("Segoe UI", 9),
    "sec":        ("Segoe UI", 9, "bold"),
    "label":      ("Segoe UI", 9),
    "label_bold": ("Segoe UI", 9, "bold"),
    "entrada":    ("Consolas", 9),
    "valor":      ("Consolas", 10, "bold"),
    "kpi_val":    ("Consolas", 11, "bold"),
    "kpi_lbl":    ("Segoe UI", 8),
    "botao":      ("Segoe UI", 9, "bold"),
    "toolbar":    ("Segoe UI", 9),
    "pequena":    ("Segoe UI", 8),
    "mono":       ("Consolas", 9),
}


class WingLabsGUI:
    """Interface Gráfica Desktop do WingLabs Studio baseada em Tkinter/ttk.

    Estruturada no estilo de ferramentas CAD/aeroespaciais como OpenRocket:
    - Menu Superior & Barra de Ferramentas (Toolbar com ações rápidas e badge de status)
    - Divisória redimensionável (PanedWindow) com Notebook de 4 abas à esquerda:
        1. Voo & Carga (condições atmosféricas ISA e critério de dimensionamento)
        2. Geometria 3D (plano de forma alar e parâmetros de refinamento PicoGK)
        3. Seções Alares (estações/seções ao longo da envergadura)
        4. XFOIL & Busca (parâmetros do solver e filtros físicos)
    - Área principal de visualização à direita:
        * Cards interativos dos Top 4 candidatos
        * Viewports com alternância Lado a Lado (Split), Perfil 2D ou Modelo 3D
        * Barra de KPIs da asa ativa
        * Ações diretas de exportação (.SVG, .DAT, .JSON, pacote completo e STL 3D)
    - Conformidade com acessibilidade WCAG 2.1 AA (contraste >= 4.5:1, foco visual
      por teclado em todos os controles navegáveis e atalhos globais Ctrl+Enter / Esc).
    """

    def __init__(self, root: tk.Tk):
        self.root = root
        self.fila: queue.Queue = queue.Queue()
        self.analisando = False
        self.gerando_3d = False
        self.cancel_event = threading.Event()
        self._resetando = False
        self._syncing_planform = False
        self._debounce_3d_id: str | None = None
        self.entries: dict[str, tk.Entry] = {}

        self.top4: list[tuple[str, dict]] = []
        self.cond_atual: env.FlightConditions | None = None
        self.cfg_atual: dict | None = None
        self.selected_idx: int = 0
        self.search_mode = tk.StringVar(value="payload")
        self.auto_pipeline = tk.BooleanVar(value=True)
        self.export_voxel_mesh = tk.BooleanVar(value=False)
        self.elliptical_transition = tk.BooleanVar(value=True)
        self.rounded_tip_cap = tk.BooleanVar(value=True)

        self.custom_sections: list[pipeline.WingSection] = []
        self.selected_section_idx: int = 0
        self._syncing_section_ui: bool = False
        self.vars_sec: dict[str, tk.StringVar] = {}
        self.vars_voo: dict[str, tk.StringVar] = {}
        self.vars_3d: dict[str, tk.StringVar] = {}
        self.vars_busca: dict[str, tk.StringVar] = {}
        self.vars_filtros: dict[str, tk.StringVar] = {}

        self._configura_janela()
        self._aplica_tema()
        self._cria_layout()
        self._atualiza_modo_ui()
        self._recalcular_secoes_base(redraw=False)
        self._atualiza_dados()
        self._desenha_3d_preview("2412")

    # ----------------------------------------------------------
    # CONFIGURAÇÃO DA JANELA & ESTILO TTK
    # ----------------------------------------------------------

    def _configura_janela(self):
        self.root.title("WingLabs Studio — Projeto e Otimização Aerodinâmica de Asas")
        self.root.geometry("1400x860")
        self.root.minsize(1120, 700)
        self.root.configure(bg=COR["bg"])
        self.root.protocol("WM_DELETE_WINDOW", self._ao_fechar)
        self.root.bind("<Control-Return>", lambda _e: self._iniciar_analise())
        self.root.bind("<Escape>", lambda _e: self._cancelar_analise())

    def _aplica_tema(self):
        style = ttk.Style()
        style.theme_use("clam")

        # Configurações globais TTK
        style.configure("TFrame", background=COR["bg"])
        style.configure("Surface.TFrame", background=COR["surface"])
        style.configure("Panel.TFrame", background=COR["panel"])
        style.configure("Toolbar.TFrame", background=COR["toolbar"])
        style.configure("TPanedwindow", background=COR["bg"])
        style.configure(
            "Sash",
            sashthickness=4,
            gripcount=0,
            background=COR["borda"],
            lightcolor=COR["borda"],
            darkcolor=COR["borda"],
            bordercolor=COR["borda"],
        )

        style.configure(
            "TLabel",
            background=COR["surface"],
            foreground=COR["texto"],
            font=FONTE["label"],
        )

        # Abas no estilo OpenRocket (Notebook moderno e nítido)
        style.configure(
            "OpenRocket.TNotebook",
            background=COR["toolbar"],
            borderwidth=0,
            bordercolor=COR["borda"],
            lightcolor=COR["borda"],
            darkcolor=COR["borda"],
            tabmargins=[2, 4, 2, 0],
        )
        style.configure(
            "OpenRocket.TNotebook.Tab",
            background=COR["toolbar"],
            foreground=COR["texto_sec"],
            font=FONTE["sec"],
            padding=[10, 6],
            borderwidth=1,
            bordercolor=COR["borda"],
            lightcolor=COR["borda"],
            darkcolor=COR["borda"],
            focuscolor=COR["azul_focus"],
        )
        style.map(
            "OpenRocket.TNotebook.Tab",
            background=[("selected", COR["surface"]), ("active", COR["panel"])],
            foreground=[("selected", COR["azul_primary"]), ("active", COR["texto"])],
            lightcolor=[("selected", COR["azul_primary"]), ("!selected", COR["borda"])],
            bordercolor=[("selected", COR["borda_forte"]), ("!selected", COR["borda"])],
            expand=[("selected", [0, 0, 0, 0]), ("!selected", [0, 0, 0, 0])],
            padding=[("selected", [10, 6]), ("active", [10, 6]), ("!selected", [10, 6])],
        )

        # Botão Primário (Ação Principal / Executar)
        style.configure(
            "Primary.TButton",
            background=COR["azul_primary"],
            foreground=COR["texto_inv"],
            font=FONTE["botao"],
            padding=(12, 6),
            borderwidth=1,
            bordercolor=COR["azul_primary"],
            lightcolor=COR["azul_primary"],
            darkcolor=COR["azul_primary"],
            relief="flat",
            focuscolor=COR["azul_focus"],
        )
        style.map(
            "Primary.TButton",
            background=[("active", COR["azul_hover"]), ("disabled", COR["borda"])],
            foreground=[("active", COR["texto_inv"]), ("disabled", COR["texto_dim"])],
            bordercolor=[("active", COR["azul_hover"]), ("disabled", COR["borda"])],
        )

        # Botão Ação Secundária / Toolbar
        style.configure(
            "Tool.TButton",
            background=COR["surface"],
            foreground=COR["texto"],
            font=FONTE["toolbar"],
            padding=(10, 5),
            borderwidth=1,
            bordercolor=COR["borda_forte"],
            lightcolor=COR["borda_forte"],
            darkcolor=COR["borda_forte"],
            relief="flat",
            focuscolor=COR["azul_focus"],
        )
        style.map(
            "Tool.TButton",
            background=[("active", COR["card_hover"]), ("disabled", COR["bg"])],
            foreground=[("active", COR["texto"]), ("disabled", COR["texto_dim"])],
            bordercolor=[("active", COR["azul_primary"]), ("!active", COR["borda_forte"])],
            relief=[("pressed", "sunken")],
        )

        # Botão de Destaque Verde (3D STL)
        style.configure(
            "Success.TButton",
            background=COR["verde"],
            foreground=COR["texto_inv"],
            font=FONTE["botao"],
            padding=(12, 6),
            borderwidth=1,
            bordercolor=COR["verde"],
            lightcolor=COR["verde"],
            darkcolor=COR["verde"],
            relief="flat",
            focuscolor=COR["azul_focus"],
        )
        style.map(
            "Success.TButton",
            background=[("active", "#10B981"), ("disabled", COR["borda"])],
            foreground=[("active", COR["texto_inv"]), ("disabled", COR["texto_dim"])],
            bordercolor=[("active", "#10B981"), ("disabled", COR["borda"])],
        )

        # Combobox escuro
        style.configure(
            "TCombobox",
            fieldbackground=COR["surface"],
            background=COR["panel"],
            foreground=COR["texto"],
            arrowcolor=COR["texto_sec"],
            bordercolor=COR["borda"],
            lightcolor=COR["borda"],
            darkcolor=COR["borda"],
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", COR["surface"])],
            selectbackground=[("readonly", COR["surface"])],
            selectforeground=[("readonly", COR["texto"])],
            background=[("readonly", COR["panel"]), ("active", COR["card_hover"])],
            foreground=[("readonly", COR["texto"])],
            bordercolor=[("focus", COR["azul_primary"])],
        )

        # Treeview / Listas tabulares estilo OpenRocket
        style.configure(
            "Treeview",
            background=COR["surface"],
            fieldbackground=COR["surface"],
            foreground=COR["texto"],
            font=FONTE["label"],
            rowheight=26,
            borderwidth=1,
        )
        style.configure(
            "Treeview.Heading",
            background=COR["panel"],
            foreground=COR["texto_sec"],
            font=FONTE["sec"],
            padding=(4, 4),
        )
        style.map(
            "Treeview",
            background=[("selected", COR["azul_soft"])],
            foreground=[("selected", COR["texto"])],
        )

        # Barra de progresso
        style.configure(
            "Wing.Horizontal.TProgressbar",
            background=COR["azul_primary"],
            troughcolor=COR["toolbar"],
            bordercolor=COR["borda"],
            lightcolor=COR["azul_primary"],
            darkcolor=COR["azul_primary"],
            thickness=8,
        )

    # ----------------------------------------------------------
    # ESTRUTURA DO LAYOUT PRINCIPAL (OPENROCKET STYLE)
    # Top Menu / Header -> Toolbar -> PanedWindow (Tabs de Config | Visor Central) -> Statusbar
    # ----------------------------------------------------------

    def _cria_layout(self):
        # 1. Barra de Menu Superior
        self._cria_menu_superior()

        # 2. Barra de Ferramentas (Toolbar com ações imediatas e status visual)
        self._cria_toolbar()

        # 3. Corpo Principal com PanedWindow (Divisória redimensionável estilo OpenRocket)
        self.paned = ttk.PanedWindow(self.root, orient="horizontal")
        self.paned.pack(fill="both", expand=True, padx=4, pady=(2, 0))

        # Painel Esquerdo: Notebook com abas de configuração organizadas
        self.panel_left = ttk.Frame(self.paned, style="Surface.TFrame", width=480)
        self.panel_left.pack_propagate(False)
        self.paned.add(self.panel_left, weight=0)

        # Painel Direito: Área de Visualização Principal e Resultados
        self.panel_right = ttk.Frame(self.paned, style="Surface.TFrame")
        self.paned.add(self.panel_right, weight=1)

        self._cria_painel_configuracoes(self.panel_left)
        self._cria_painel_visualizacao(self.panel_right)

        # 4. Barra de Status Inferior (Status, progresso e mensagens)
        self._cria_statusbar()

    # ----------------------------------------------------------
    # MENU SUPERIOR
    # ----------------------------------------------------------

    def _cria_menu_superior(self):
        menubar = tk.Menu(self.root, bg=COR["surface"], fg=COR["texto"])
        
        # Menu Arquivo
        menu_arquivo = tk.Menu(menubar, tearoff=0, bg=COR["surface"], fg=COR["texto"])
        menu_arquivo.add_command(label="Executar Otimização (Ctrl+Enter)", command=self._iniciar_analise)
        menu_arquivo.add_command(label="Cancelar Processo (Esc)", command=self._cancelar_analise)
        menu_arquivo.add_separator()
        menu_arquivo.add_command(label="Exportar Perfil SVG...", command=lambda: self._exportar("svg"))
        menu_arquivo.add_command(label="Exportar Coordenadas DAT...", command=lambda: self._exportar("dat"))
        menu_arquivo.add_command(label="Exportar Metadados JSON...", command=lambda: self._exportar("json"))
        menu_arquivo.add_command(label="Exportar Pacote 2D Completo...", command=lambda: self._exportar("all"))
        menu_arquivo.add_separator()
        menu_arquivo.add_command(label="Gerar Geometria 3D STL...", command=self._gerar_3d_selecionada)
        menu_arquivo.add_separator()
        menu_arquivo.add_command(label="Sair", command=self._ao_fechar)
        menubar.add_cascade(label="Arquivo", menu=menu_arquivo)

        # Menu Editar
        menu_editar = tk.Menu(menubar, tearoff=0, bg=COR["surface"], fg=COR["texto"])
        menu_editar.add_command(label="Restaurar Parâmetros Padrão", command=self._resetar_padrao)
        menu_editar.add_command(label="Recalcular Estações da Asa", command=lambda: self._recalcular_secoes_base(redraw=True))
        menubar.add_cascade(label="Editar", menu=menu_editar)

        # Menu Visualização
        menu_view = tk.Menu(menubar, tearoff=0, bg=COR["surface"], fg=COR["texto"])
        menu_view.add_command(label="Apenas Perfil 2D", command=lambda: self._selecionar_view_tab(0))
        menu_view.add_command(label="Apenas Modelo 3D", command=lambda: self._selecionar_view_tab(1))
        menu_view.add_command(label="Visão Dividida (2D + 3D)", command=lambda: self._selecionar_view_tab(2))
        menubar.add_cascade(label="Exibir", menu=menu_view)

        # Menu Ajuda
        menu_ajuda = tk.Menu(menubar, tearoff=0, bg=COR["surface"], fg=COR["texto"])
        menu_ajuda.add_command(label="Sobre WingLabs Studio", command=self._mostrar_sobre)
        menubar.add_cascade(label="Ajuda", menu=menu_ajuda)

        self.root.config(menu=menubar)

    # ----------------------------------------------------------
    # BARRA DE FERRAMENTAS (TOOLBAR)
    # ----------------------------------------------------------

    def _cria_toolbar(self):
        tb = tk.Frame(self.root, bg=COR["toolbar"], height=44, bd=0, highlightthickness=1, highlightbackground=COR["borda"])
        tb.pack(fill="x", padx=4, pady=(2, 0))
        tb.pack_propagate(False)

        # Grupo Esquerdo: Título & Ações Principais
        left_grp = tk.Frame(tb, bg=COR["toolbar"])
        left_grp.pack(side="left", padx=8, pady=4)

        tk.Label(
            left_grp, text="✈ WingLabs Studio",
            bg=COR["toolbar"], fg=COR["azul_primary"], font=FONTE["brand"]
        ).pack(side="left", padx=(0, 12))

        # Divisória vertical
        tk.Frame(left_grp, bg=COR["borda_forte"], width=1, height=24).pack(side="left", padx=(0, 10))

        self.btn_tb_exec = ttk.Button(
            left_grp, text="▶  Executar Otimização",
            style="Primary.TButton", command=self._iniciar_analise
        )
        self.btn_tb_exec.pack(side="left", padx=(0, 4))

        self.btn_tb_reset = ttk.Button(
            left_grp, text="↺  Padrões",
            style="Tool.TButton", command=self._resetar_padrao
        )
        self.btn_tb_reset.pack(side="left", padx=(0, 4))

        self.btn_tb_3d = ttk.Button(
            left_grp, text="⚙  Gerar STL 3D",
            style="Success.TButton", command=self._gerar_3d_selecionada
        )
        self.btn_tb_3d.pack(side="left", padx=(0, 8))

        # Checkbox pipeline automática na toolbar
        tk.Checkbutton(
            left_grp,
            text="Pipeline 3D Automática",
            variable=self.auto_pipeline,
            bg=COR["toolbar"], fg=COR["texto"],
            selectcolor=COR["surface"], activebackground=COR["toolbar"],
            activeforeground=COR["texto"], font=FONTE["pequena"],
        ).pack(side="left", padx=4)

        # Grupo Direito: Indicador de Estado / Badge
        right_grp = tk.Frame(tb, bg=COR["toolbar"])
        right_grp.pack(side="right", padx=8, pady=4)

        self.badge_pipeline = tk.Label(
            right_grp, text="● PRONTO", bg=COR["surface"], fg=COR["verde"],
            font=FONTE["label_bold"], bd=0, highlightthickness=1, highlightbackground=COR["borda"], padx=10, pady=3
        )
        self.badge_pipeline.pack(side="right")

    # ----------------------------------------------------------
    # PAINEL ESQUERDO: ABAS DE CONFIGURAÇÃO (ESTILO OPENROCKET)
    # Aba 1: Voo & Otimização
    # Aba 2: Geometria Alar 3D
    # Aba 3: Estações / Seções
    # Aba 4: XFOIL & Parâmetros Avançados
    # ----------------------------------------------------------

    def _cria_painel_configuracoes(self, parent: ttk.Frame):
        container = tk.Frame(parent, bg=COR["surface"], bd=0, highlightthickness=1, highlightbackground=COR["borda"])
        container.pack(fill="both", expand=True)

        # Cabeçalho da seção
        hdr = tk.Frame(container, bg=COR["panel"], padx=10, pady=6)
        hdr.pack(fill="x")
        tk.Label(
            hdr, text="PARÂMETROS DO PROJETO",
            bg=COR["panel"], fg=COR["texto_sec"], font=FONTE["sec"]
        ).pack(side="left")

        # Notebook de abas OpenRocket
        self.nb_config = ttk.Notebook(container, style="OpenRocket.TNotebook")
        self.nb_config.pack(fill="both", expand=True, padx=2, pady=2)

        tab_voo = ttk.Frame(self.nb_config, style="Surface.TFrame")
        tab_geom = ttk.Frame(self.nb_config, style="Surface.TFrame")
        tab_sec = ttk.Frame(self.nb_config, style="Surface.TFrame")
        tab_adv = ttk.Frame(self.nb_config, style="Surface.TFrame")

        self.nb_config.add(tab_voo, text="1. Voo & Carga")
        self.nb_config.add(tab_geom, text="2. Geometria 3D")
        self.nb_config.add(tab_sec, text="3. Seções Alares")
        self.nb_config.add(tab_adv, text="4. XFOIL & Busca")

        self._cria_aba_voo(tab_voo)
        self._cria_aba_geometria(tab_geom)
        self._cria_aba_secoes(tab_sec)
        self._cria_aba_avancado(tab_adv)

    # --- ABA 1: VOO & CARGA ---
    def _cria_aba_voo(self, parent: ttk.Frame):
        p = self._cria_scrollable_container(parent)

        # Card: Modo de Dimensionamento
        sec_modo = self._openrocket_group(p, "Critério de Dimensionamento")
        seg = tk.Frame(sec_modo, bg=COR["surface"])
        seg.pack(fill="x", padx=10, pady=6)

        self.btn_modo_payload = tk.Button(
            seg, text="Massa / Carga Paga (kg)", relief="flat", bd=0, cursor="hand2",
            highlightthickness=1, highlightbackground=COR["borda_forte"], highlightcolor=COR["azul_focus"],
            activebackground=COR["azul_hover"], activeforeground=COR["texto_inv"],
            font=FONTE["sec"], pady=5, command=lambda: self._set_modo("payload"),
        )
        self.btn_modo_payload.pack(side="left", fill="x", expand=True, padx=(0, 4))

        self.btn_modo_cl = tk.Button(
            seg, text="Coeficiente CL Alvo Fixo", relief="flat", bd=0, cursor="hand2",
            highlightthickness=1, highlightbackground=COR["borda_forte"], highlightcolor=COR["azul_focus"],
            activebackground=COR["azul_hover"], activeforeground=COR["texto_inv"],
            font=FONTE["sec"], pady=5, command=lambda: self._set_modo("target_cl"),
        )
        self.btn_modo_cl.pack(side="left", fill="x", expand=True, padx=(4, 0))

        # Card: Condições Atmosféricas
        sec_atmo = self._openrocket_group(p, "Condições Operacionais de Voo")
        grid_v = tk.Frame(sec_atmo, bg=COR["surface"])
        grid_v.pack(fill="x", padx=8, pady=4)
        grid_v.columnconfigure(0, weight=1)
        grid_v.columnconfigure(1, weight=1)

        self._campo_grid(grid_v, "altitude", "Altitude de Voo (m)", "1500", 0, 0, self.vars_voo, self._atualiza_dados)
        self._campo_grid(grid_v, "velocity", "Velocidade de Cruzeiro (m/s)", "60", 0, 1, self.vars_voo, self._atualiza_dados)

        self.frame_payload_input = tk.Frame(sec_atmo, bg=COR["surface"])
        self._campo(self.frame_payload_input, "payload_kg", "Massa Total / Carga (kg)", "120", self.vars_voo, self._atualiza_dados)

        self.frame_cl_input = tk.Frame(sec_atmo, bg=COR["surface"])
        self._campo(self.frame_cl_input, "target_cl", "Coeficiente de Sustentação Alvo (CL)", "0.8", self.vars_voo, self._atualiza_dados)

        # Card: Painel de Resultados Atmosféricos em Tempo Real
        sec_calc = self._openrocket_group(p, "Diagnóstico Atmosférico & Requisitos")
        box_calc = tk.Frame(sec_calc, bg=COR["panel"], bd=0, highlightthickness=1, highlightbackground=COR["borda"], padx=8, pady=6)
        box_calc.pack(fill="x", padx=10, pady=6)

        self.lbl_re = self._mini_kv(box_calc, "Número de Reynolds (Re)", "—")
        self.lbl_mach = self._mini_kv(box_calc, "Número de Mach (M)", "—")
        self.lbl_rho = self._mini_kv(box_calc, "Densidade do Ar ρ (kg/m³)", "—")
        self.lbl_area = self._mini_kv(box_calc, "Área Projetada da Asa S", "—")
        self.lbl_clreq = self._mini_kv(box_calc, "CL Requerido para Sustentação", "—", COR["azul_primary"])

    # --- ABA 2: GEOMETRIA ALAR 3D ---
    def _cria_aba_geometria(self, parent: ttk.Frame):
        p = self._cria_scrollable_container(parent)

        sec_plan = self._openrocket_group(p, "Plano de Forma da Asa")
        g1 = tk.Frame(sec_plan, bg=COR["surface"])
        g1.pack(fill="x", padx=8, pady=4)
        g1.columnconfigure(0, weight=1)
        g1.columnconfigure(1, weight=1)

        campos_g1 = [
            ("span_mm", "Envergadura Total (mm)", "5000", 0, 0),
            ("root_chord_mm", "Corda na Raiz (mm)", "1200", 0, 1),
            ("tip_chord_mm", "Corda na Ponta (mm)", "700", 1, 0),
            ("taper_ratio", "Afilamento (λ = ct/cr)", "0.583", 1, 1),
            ("aspect_ratio", "Alongamento (AR)", "5.26", 2, 0),
            ("wing_sweep_deg", "Enflechamento (°)", "0", 2, 1),
            ("tip_twist_deg", "Torção Geométrica (°)", "0", 3, 0),
            ("wing_dihedral_deg", "Ângulo de Diedro (°)", "0", 3, 1),
        ]
        for key, lbl, dft, r, c in campos_g1:
            self._campo_grid(g1, key, lbl, dft, r, c, self.vars_3d, lambda k=key: self._ao_editar_3d(k))

        sec_ref = self._openrocket_group(p, "Refinamento & Geração PicoGK")
        g2 = tk.Frame(sec_ref, bg=COR["surface"])
        g2.pack(fill="x", padx=8, pady=4)
        g2.columnconfigure(0, weight=1)
        g2.columnconfigure(1, weight=1)

        campos_g2 = [
            ("section_size_mm", "Espaçamento Seções (mm)", "100", 0, 0),
            ("voxel_size_mm", "Tamanho do Voxel (mm)", "1.0", 0, 1),
            ("shell_thickness_mm", "Espessura Casca (mm, 0=sólida)", "0", 1, 0),
            ("tip_chanfer_deg", "Chanfro da Ponta (°)", "0", 1, 1),
            ("tip_cap_radius_mm", "Raio de Curvatura Ponta (mm)", "20", 2, 0),
        ]
        for key, lbl, dft, r, c in campos_g2:
            self._campo_grid(g2, key, lbl, dft, r, c, self.vars_3d, lambda k=key: self._ao_editar_3d(k))

        sec_opt = self._openrocket_group(p, "Opções de Superfície")
        f_chk = tk.Frame(sec_opt, bg=COR["surface"])
        f_chk.pack(fill="x", padx=10, pady=4)

        tk.Checkbutton(
            f_chk, text="Transição Elíptica entre Seções",
            variable=self.elliptical_transition, command=lambda: self._ao_editar_3d("elliptical_transition"),
            bg=COR["surface"], fg=COR["texto"], selectcolor=COR["surface"],
            activebackground=COR["surface"], activeforeground=COR["texto"], font=FONTE["label"],
        ).pack(anchor="w", pady=2)

        tk.Checkbutton(
            f_chk, text="Fechamento de Ponta Cilíndrico/Arredondado",
            variable=self.rounded_tip_cap, command=lambda: self._ao_editar_3d("rounded_tip_cap"),
            bg=COR["surface"], fg=COR["texto"], selectcolor=COR["surface"],
            activebackground=COR["surface"], activeforeground=COR["texto"], font=FONTE["label"],
        ).pack(anchor="w", pady=2)

        tk.Checkbutton(
            f_chk, text="Exportar Malha Voxel Adicional (Marching Cubes)",
            variable=self.export_voxel_mesh,
            bg=COR["surface"], fg=COR["texto"], selectcolor=COR["surface"],
            activebackground=COR["surface"], activeforeground=COR["texto"], font=FONTE["label"],
        ).pack(anchor="w", pady=2)

    # --- ABA 3: SEÇÕES ALARES ---
    def _cria_aba_secoes(self, parent: ttk.Frame):
        p = self._cria_scrollable_container(parent)

        sec_nav = self._openrocket_group(p, "Navegação entre Estações")
        f_ctrl = tk.Frame(sec_nav, bg=COR["surface"], padx=8, pady=6)
        f_ctrl.pack(fill="x")

        nav_row = tk.Frame(f_ctrl, bg=COR["surface"])
        nav_row.pack(fill="x", pady=(0, 6))

        tk.Button(
            nav_row, text="◀", font=FONTE["botao"], width=3,
            relief="flat", bd=0, highlightthickness=1, highlightbackground=COR["borda_forte"],
            activebackground=COR["card_hover"], activeforeground=COR["texto"],
            command=lambda: self._nav_secao(-1), bg=COR["toolbar"], fg=COR["texto"]
        ).pack(side="left", padx=(0, 4))

        self.var_sec_combo = tk.StringVar()
        self.cmb_secao = ttk.Combobox(
            nav_row, textvariable=self.var_sec_combo, state="readonly", font=FONTE["label"]
        )
        self.cmb_secao.pack(side="left", fill="x", expand=True)
        self.cmb_secao.bind("<<ComboboxSelected>>", lambda _e: self._ao_selecionar_combo_secao())

        tk.Button(
            nav_row, text="▶", font=FONTE["botao"], width=3,
            relief="flat", bd=0, highlightthickness=1, highlightbackground=COR["borda_forte"],
            activebackground=COR["card_hover"], activeforeground=COR["texto"],
            command=lambda: self._nav_secao(1), bg=COR["toolbar"], fg=COR["texto"]
        ).pack(side="left", padx=(4, 0))

        act_row = tk.Frame(f_ctrl, bg=COR["surface"])
        act_row.pack(fill="x")

        ttk.Button(act_row, text="+ Inserir Estação", style="Tool.TButton", command=self._inserir_secao).pack(side="left", fill="x", expand=True, padx=(0, 2))
        ttk.Button(act_row, text="- Remover Estação", style="Tool.TButton", command=self._remover_secao).pack(side="left", fill="x", expand=True, padx=(2, 2))
        ttk.Button(act_row, text="↺ Auto Padrão", style="Tool.TButton", command=lambda: self._recalcular_secoes_base(redraw=True)).pack(side="left", fill="x", expand=True, padx=(2, 0))

        sec_vals = self._openrocket_group(p, "Propriedades da Seção Selecionada")
        g_s = tk.Frame(sec_vals, bg=COR["surface"])
        g_s.pack(fill="x", padx=8, pady=4)
        g_s.columnconfigure(0, weight=1)
        g_s.columnconfigure(1, weight=1)

        campos_sec = [
            ("sec_z_mm", "Posição Z ao Longo da Asa (mm)", "0", 0, 0),
            ("sec_chord_mm", "Comprimento da Corda (mm)", "1200", 0, 1),
            ("sec_sweep_x_mm", "Deslocamento X Enflecham. (mm)", "0", 1, 0),
            ("sec_dihedral_y_mm", "Elevação Y Diedro (mm)", "0", 1, 1),
            ("sec_twist_deg", "Ângulo de Torção Local (°)", "0", 2, 0),
            ("sec_thickness_pct", "Fator Escala Espessura (%)", "100", 2, 1),
        ]
        for key, lbl, dft, r, c in campos_sec:
            self._campo_grid(g_s, key, lbl, dft, r, c, self.vars_sec, self._ao_editar_secao_individual, accent_color=COR["azul_primary"])

    # --- ABA 4: XFOIL & BUSCA AVANÇADA ---
    def _cria_aba_avancado(self, parent: ttk.Frame):
        p = self._cria_scrollable_container(parent)

        sec_xfoil = self._openrocket_group(p, "Parâmetros do Resolvedor XFOIL")
        g_x = tk.Frame(sec_xfoil, bg=COR["surface"])
        g_x.pack(fill="x", padx=8, pady=4)
        g_x.columnconfigure(0, weight=1)
        g_x.columnconfigure(1, weight=1)

        campos_x = [
            ("cl_tolerance", "Tolerância CL Requerido (±)", "0.15", 0, 0),
            ("camber_max", "Camber Máximo Permitido (0-9)", "6", 0, 1),
            ("alpha_start", "Ângulo α Inicial (°)", "0", 1, 0),
            ("alpha_end", "Ângulo α Final (°)", "0", 1, 1),
            ("alpha_step", "Passo de Varredura α (°)", "0.0", 2, 0),
            ("n_panels", "Resolução em Painéis XFOIL", "500", 2, 1),
            ("n_iterations", "Limite de Iterações Viscosas", "200", 3, 0),
            ("n_threads", "Threads Paralelas da CPU", "6", 3, 1),
        ]
        for key, lbl, dft, r, c in campos_x:
            self._campo_grid(g_x, key, lbl, dft, r, c, self.vars_busca, self._atualiza_dados)

        self._campo(sec_xfoil, "espessuras", "Espessuras Relativas a Testar (% c)", "8,10,12,15,18", self.vars_busca, self._atualiza_dados)

        sec_filt = self._openrocket_group(p, "Filtros Aerodinâmicos Adicionais")
        g_f = tk.Frame(sec_filt, bg=COR["surface"])
        g_f.pack(fill="x", padx=8, pady=4)
        g_f.columnconfigure(0, weight=1)
        g_f.columnconfigure(1, weight=1)

        for idx_f, (k, l, d) in enumerate([("cd_min", "CD Mínimo Aceitável (0=auto)", "0"), ("eff_max", "CL/CD Máx Teórico (0=auto)", "0")]):
            self._campo_grid(g_f, k, l, d, 0, idx_f, self.vars_filtros, self._atualiza_dados)

    # ----------------------------------------------------------
    # PAINEL DIREITO: VISUALIZAÇÃO PRINCIPAL E RESULTADOS
    # Estilo OpenRocket: Top 4 Tabela/Cards -> Viewports (Abas 2D/3D/Split) -> Detalhes da Asa
    # ----------------------------------------------------------

    def _cria_painel_visualizacao(self, parent: ttk.Frame):
        container = tk.Frame(parent, bg=COR["bg"])
        container.pack(fill="both", expand=True, padx=2, pady=0)

        # 1. Tabela / Cards de Resultados Selecionáveis (Top 4 Perfis)
        top_frame = tk.Frame(container, bg=COR["surface"], bd=0, highlightthickness=1, highlightbackground=COR["borda"])
        top_frame.pack(fill="x", pady=(0, 4))

        hdr_top = tk.Frame(top_frame, bg=COR["panel"], padx=10, pady=5)
        hdr_top.pack(fill="x")
        tk.Label(
            hdr_top, text="CONFIGURAÇÕES OTIMIZADAS (TOP 4 CANDIDATOS)",
            bg=COR["panel"], fg=COR["texto_sec"], font=FONTE["sec"]
        ).pack(side="left")
        tk.Label(
            hdr_top, text="Selecione um candidato para atualizar o modelo 2D e 3D",
            bg=COR["panel"], fg=COR["texto_dim"], font=FONTE["pequena"]
        ).pack(side="right")

        self.cards_frame = tk.Frame(top_frame, bg=COR["surface"], padx=4, pady=4)
        self.cards_frame.pack(fill="x")
        self.top4_widgets: list[dict] = []

        for i in range(4):
            self.cards_frame.columnconfigure(i, weight=1, uniform="top4")
            card = tk.Frame(
                self.cards_frame, bg=COR["panel"], bd=0,
                highlightbackground=COR["borda"], highlightcolor=COR["azul_focus"],
                highlightthickness=2, padx=8, pady=6, cursor="hand2", takefocus=1
            )
            card.grid(row=0, column=i, sticky="nsew", padx=3, pady=2)

            hdr_row = tk.Frame(card, bg=COR["panel"])
            hdr_row.pack(fill="x")
            lbl_rank = tk.Label(hdr_row, text=f"Opção #{i+1}", bg=COR["panel"], fg=COR["azul_primary"], font=FONTE["label_bold"])
            lbl_rank.pack(side="left")
            lbl_tag = tk.Label(hdr_row, text="", bg=COR["panel"], fg=COR["verde"], font=FONTE["pequena"])
            lbl_tag.pack(side="right")

            lbl_code = tk.Label(card, text="NACA —", bg=COR["panel"], fg=COR["texto"], font=("Segoe UI", 11, "bold"))
            lbl_code.pack(anchor="w", pady=(2, 2))

            lbl_eff = tk.Label(card, text="CL/CD: —", bg=COR["panel"], fg=COR["verde"], font=FONTE["valor"])
            lbl_eff.pack(anchor="w")

            lbl_meta = tk.Label(card, text="CL — | CD — | α —", bg=COR["panel"], fg=COR["texto_dim"], font=FONTE["pequena"])
            lbl_meta.pack(anchor="w", pady=(1, 0))

            card.bind("<Return>", lambda e, idx=i: self._selecionar_asa(idx))
            card.bind("<space>", lambda e, idx=i: self._selecionar_asa(idx))
            card.bind("<FocusIn>", lambda e, idx=i: self._focus_card(idx, True))
            card.bind("<FocusOut>", lambda e, idx=i: self._focus_card(idx, False))
            for widget in (card, hdr_row, lbl_rank, lbl_tag, lbl_code, lbl_eff, lbl_meta):
                widget.bind("<Button-1>", lambda e, idx=i, c=card: (c.focus_set(), self._selecionar_asa(idx)))
                widget.bind("<Enter>", lambda e, idx=i: self._hover_card(idx, True))
                widget.bind("<Leave>", lambda e, idx=i: self._hover_card(idx, False))

            self.top4_widgets.append({
                "card": card, "hdr": hdr_row, "rank": lbl_rank,
                "tag": lbl_tag, "code": lbl_code, "eff": lbl_eff, "meta": lbl_meta
            })

        # 2. Área Central de Visualização Gráfica com Barra de Alternância (Split / 2D / 3D)
        view_container = tk.Frame(container, bg=COR["surface"], bd=0, highlightthickness=1, highlightbackground=COR["borda"])
        view_container.pack(fill="both", expand=True, pady=(0, 4))

        view_header = tk.Frame(view_container, bg=COR["panel"], padx=8, pady=4)
        view_header.pack(fill="x")

        tk.Label(
            view_header, text="VISUALIZAÇÃO DO MODELO",
            bg=COR["panel"], fg=COR["texto_sec"], font=FONTE["sec"]
        ).pack(side="left")

        # Seletor de visualização estilo OpenRocket
        view_btn_box = tk.Frame(view_header, bg=COR["panel"])
        view_btn_box.pack(side="right")

        self.btn_view_split = tk.Button(
            view_btn_box, text="Lado a Lado (2D + 3D)", font=FONTE["pequena"],
            relief="flat", bd=0, highlightthickness=1, highlightbackground=COR["borda_forte"],
            activebackground=COR["azul_hover"], activeforeground=COR["texto_inv"],
            padx=8, pady=2, cursor="hand2",
            command=lambda: self._set_view_mode("split")
        )
        self.btn_view_split.pack(side="left", padx=2)

        self.btn_view_2d = tk.Button(
            view_btn_box, text="Perfil 2D XFOIL", font=FONTE["pequena"],
            relief="flat", bd=0, highlightthickness=1, highlightbackground=COR["borda_forte"],
            activebackground=COR["azul_hover"], activeforeground=COR["texto_inv"],
            padx=8, pady=2, cursor="hand2",
            command=lambda: self._set_view_mode("2d")
        )
        self.btn_view_2d.pack(side="left", padx=2)

        self.btn_view_3d = tk.Button(
            view_btn_box, text="Modelo 3D PicoGK", font=FONTE["pequena"],
            relief="flat", bd=0, highlightthickness=1, highlightbackground=COR["borda_forte"],
            activebackground=COR["azul_hover"], activeforeground=COR["texto_inv"],
            padx=8, pady=2, cursor="hand2",
            command=lambda: self._set_view_mode("3d")
        )
        self.btn_view_3d.pack(side="left", padx=2)

        # Container interno das viewports
        self.viewport_body = tk.Frame(view_container, bg=COR["surface"])
        self.viewport_body.pack(fill="both", expand=True)

        self.split_pane = ttk.PanedWindow(self.viewport_body, orient="horizontal")

        self.frame_2d = tk.Frame(self.viewport_body, bg=COR["surface"])
        self.frame_3d = tk.Frame(self.viewport_body, bg=COR["surface"])

        # Configura figura 2D (Fundo claro técnico, bordas limpas e alto contraste)
        self.fig_2d, self.ax_2d = plt.subplots(figsize=(5.0, 3.2), facecolor=COR["surface"])
        self.canvas_2d = FigureCanvasTkAgg(self.fig_2d, master=self.frame_2d)
        self.w2d = self.canvas_2d.get_tk_widget()
        self.w2d.configure(bg=COR["surface"], highlightthickness=0, bd=0)
        self.w2d.pack(fill="both", expand=True)
        self._limpa_grafico_2d()

        # Configura figura 3D (Arraste para girar)
        self.fig_3d = plt.figure(figsize=(5.0, 3.2), facecolor=COR["surface"])
        self.ax_3d = self.fig_3d.add_subplot(111, projection="3d")
        self.canvas_3d = FigureCanvasTkAgg(self.fig_3d, master=self.frame_3d)
        self.w3d = self.canvas_3d.get_tk_widget()
        self.w3d.configure(bg=COR["surface"], highlightthickness=0, bd=0)
        self.w3d.pack(fill="both", expand=True)

        self._set_view_mode("split")

        # 3. Painel Inferior de KPIs da Asa Ativa & Barra de Ações de Exportação
        bot_frame = tk.Frame(container, bg=COR["surface"], bd=0, highlightthickness=1, highlightbackground=COR["borda"], padx=8, pady=6)
        bot_frame.pack(fill="x")

        # Grade de KPIs
        self.kpi_bar = tk.Frame(bot_frame, bg=COR["panel"], bd=0, highlightthickness=1, highlightbackground=COR["borda"])
        self.kpi_bar.pack(fill="x", pady=(0, 6))
        self.kpi_labels: dict[str, tk.Label] = {}
        kpi_defs = [
            ("Aerofólio Ativo", "code"),
            ("CL Sustentação", "cl"),
            ("CD Arrasto", "cd"),
            ("Eficiência (CL/CD)", "eff"),
            ("Ângulo Ótimo (α)", "alpha"),
            ("Capacidade Sustentação", "lift"),
        ]
        for idx_k, (title, key) in enumerate(kpi_defs):
            self.kpi_bar.columnconfigure(idx_k, weight=1, uniform="kpi")
            box = tk.Frame(self.kpi_bar, bg=COR["panel"], padx=8, pady=4)
            box.grid(row=0, column=idx_k, sticky="nsew")
            if idx_k > 0:
                tk.Frame(self.kpi_bar, bg=COR["borda"], width=1).grid(row=0, column=idx_k, sticky="nsw")
            tk.Label(box, text=title, bg=COR["panel"], fg=COR["texto_dim"], font=FONTE["kpi_lbl"]).pack(anchor="w")
            lbl = tk.Label(box, text="—", bg=COR["panel"], fg=COR["texto"], font=FONTE["kpi_val"])
            lbl.pack(anchor="w")
            self.kpi_labels[key] = lbl

        # Barra de Botões de Exportação
        btn_bar = tk.Frame(bot_frame, bg=COR["surface"])
        btn_bar.pack(fill="x")

        ttk.Button(btn_bar, text="Salvar Perfil (.SVG)", style="Tool.TButton", command=lambda: self._exportar("svg")).pack(side="left", padx=(0, 4))
        ttk.Button(btn_bar, text="Salvar Coordenadas (.DAT)", style="Tool.TButton", command=lambda: self._exportar("dat")).pack(side="left", padx=(0, 4))
        ttk.Button(btn_bar, text="Salvar Metadados (.JSON)", style="Tool.TButton", command=lambda: self._exportar("json")).pack(side="left", padx=(0, 4))
        ttk.Button(btn_bar, text="Exportar Pacote Completo", style="Tool.TButton", command=lambda: self._exportar("all")).pack(side="left", padx=(0, 4))

        self.btn_3d = ttk.Button(btn_bar, text="⚙  Gerar Asa 3D (.STL via PicoGK)", style="Success.TButton", command=self._gerar_3d_selecionada)
        self.btn_3d.pack(side="right")

    def _set_view_mode(self, mode: str):
        # Desempacota
        self.split_pane.pack_forget()
        self.frame_2d.pack_forget()
        self.frame_3d.pack_forget()
        for p in self.split_pane.panes():
            self.split_pane.forget(p)

        # Estilo dos botões de seleção
        for btn, m in [(self.btn_view_split, "split"), (self.btn_view_2d, "2d"), (self.btn_view_3d, "3d")]:
            if m == mode:
                btn.config(bg=COR["azul_primary"], fg=COR["texto_inv"], highlightbackground=COR["azul_primary"])
            else:
                btn.config(bg=COR["panel"], fg=COR["texto"], highlightbackground=COR["borda_forte"])

        if mode == "split":
            self.split_pane.pack(fill="both", expand=True)
            self.split_pane.add(self.frame_2d, weight=1)
            self.split_pane.add(self.frame_3d, weight=1)
        elif mode == "2d":
            self.frame_2d.pack(fill="both", expand=True)
        elif mode == "3d":
            self.frame_3d.pack(fill="both", expand=True)

        self.canvas_2d.draw_idle()
        self.canvas_3d.draw_idle()

    def _selecionar_view_tab(self, idx: int):
        modes = ["2d", "3d", "split"]
        if 0 <= idx < len(modes):
            self._set_view_mode(modes[idx])

    # ----------------------------------------------------------
    # BARRA DE STATUS INFERIOR
    # ----------------------------------------------------------

    def _cria_statusbar(self):
        sb = tk.Frame(self.root, bg=COR["toolbar"], height=28, bd=0, highlightthickness=1, highlightbackground=COR["borda"])
        sb.pack(fill="x", side="bottom")
        sb.pack_propagate(False)

        self.lbl_status = tk.Label(
            sb, text="Pronto para otimização ou edição de parâmetros.",
            bg=COR["toolbar"], fg=COR["texto_sec"], font=FONTE["pequena"], anchor="w"
        )
        self.lbl_status.pack(side="left", padx=10)

        self.lbl_log = tk.Label(
            sb, text="", bg=COR["toolbar"], fg=COR["azul_primary"], font=FONTE["mono"], anchor="w"
        )
        self.lbl_log.pack(side="left", padx=10, fill="x", expand=True)

        self.progresso = ttk.Progressbar(
            sb, style="Wing.Horizontal.TProgressbar", mode="determinate", maximum=100, length=180
        )
        self.progresso.pack(side="right", padx=10, pady=6)

    # ----------------------------------------------------------
    # COMPONENTES AUXILIARES DE UI (ESTILO OPENROCKET)
    # ----------------------------------------------------------

    def _cria_scrollable_container(self, parent: ttk.Frame) -> tk.Frame:
        canvas = tk.Canvas(parent, bg=COR["surface"], highlightthickness=0, bd=0)
        scrollable_frame = tk.Frame(canvas, bg=COR["surface"])

        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all")),
        )
        win_id = canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.bind(
            "<Configure>",
            lambda e: canvas.itemconfigure(win_id, width=e.width),
        )

        canvas.pack(side="left", fill="both", expand=True)
        self._bind_mousewheel(scrollable_frame, canvas)
        return scrollable_frame

    def _openrocket_group(self, parent: tk.Frame, titulo: str) -> tk.Frame:
        """Cria um grupo com borda compatível com o tema escuro no estilo OpenRocket."""
        outer = tk.Frame(
            parent, bg=COR["surface"], bd=0,
            highlightbackground=COR["borda"], highlightcolor=COR["borda"],
            highlightthickness=1,
        )
        outer.pack(fill="x", padx=8, pady=6)

        hdr = tk.Frame(outer, bg=COR["panel"], padx=8, pady=4)
        hdr.pack(fill="x")
        tk.Label(
            hdr, text=titulo, font=FONTE["label_bold"],
            bg=COR["panel"], fg=COR["texto_sec"],
        ).pack(side="left")

        sep = tk.Frame(outer, bg=COR["borda"], height=1)
        sep.pack(fill="x")

        body = tk.Frame(outer, bg=COR["surface"], padx=4, pady=4)
        body.pack(fill="x")
        return body

    def _campo_grid(
        self,
        parent: tk.Frame,
        key: str,
        label: str,
        padrao: str,
        row: int,
        col: int,
        dic: dict[str, tk.StringVar],
        on_change=None,
        accent_color: str = COR["azul_primary"],
        pady: int = 3,
    ):
        cell = tk.Frame(parent, bg=COR["surface"])
        cell.grid(row=row, column=col, sticky="ew", padx=4, pady=pady)
        tk.Label(cell, text=label, bg=COR["surface"], fg=COR["texto_sec"], font=FONTE["label"]).pack(anchor="w")
        var = tk.StringVar(value=padrao)
        if on_change:
            var.trace_add("write", lambda *_: on_change())
        ent = tk.Entry(
            cell, textvariable=var, bg=COR["surface"], fg=COR["texto"],
            insertbackground=accent_color, font=FONTE["entrada"], relief="flat", bd=0,
            highlightthickness=1, highlightbackground=COR["borda"], highlightcolor=accent_color
        )
        ent.pack(fill="x", pady=(2, 0))
        dic[key] = var
        self.entries[key] = ent

    def _campo(self, parent, key: str, label: str, padrao: str, dic: dict, on_change=None):
        tk.Label(parent, text=label, bg=COR["surface"], fg=COR["texto_sec"], font=FONTE["label"]).pack(anchor="w", padx=4, pady=(4, 0))
        var = tk.StringVar(value=padrao)
        if on_change:
            var.trace_add("write", lambda *_: on_change())
        ent = tk.Entry(
            parent, textvariable=var, bg=COR["surface"], fg=COR["texto"],
            insertbackground=COR["azul_primary"], font=FONTE["entrada"], relief="flat", bd=0,
            highlightthickness=1, highlightbackground=COR["borda"], highlightcolor=COR["azul_primary"]
        )
        ent.pack(fill="x", padx=4, pady=(2, 4))
        dic[key] = var
        self.entries[key] = ent

    def _mini_kv(self, parent, k: str, v: str, color: str = COR["texto"]) -> tk.Label:
        row = tk.Frame(parent, bg=parent["bg"])
        row.pack(fill="x", pady=2)
        tk.Label(row, text=f"{k}:", bg=parent["bg"], fg=COR["texto_sec"], font=FONTE["label"]).pack(side="left")
        lbl = tk.Label(row, text=v, bg=parent["bg"], fg=color, font=FONTE["valor"])
        lbl.pack(side="right")
        return lbl

    def _bind_mousewheel(self, widget, canvas):
        def _on_wheel(e):
            bbox = canvas.bbox("all")
            if bbox and (bbox[3] - bbox[1]) > canvas.winfo_height():
                canvas.yview_scroll(-1 * (e.delta // 120), "units")

        def _on_enter(_e):
            canvas.bind_all("<MouseWheel>", _on_wheel)

        def _on_leave(_e):
            canvas.unbind_all("<MouseWheel>")

        canvas.bind("<Enter>", _on_enter)
        canvas.bind("<Leave>", _on_leave)
        widget.bind("<Enter>", _on_enter)
        widget.bind("<Leave>", _on_leave)

    # ----------------------------------------------------------
    # CONTROLES DE INTERAÇÃO & MODO
    # ----------------------------------------------------------

    def _focus_card(self, idx: int, focused: bool):
        if idx >= len(self.top4_widgets):
            return
        is_sel = (idx < len(self.top4) and idx == self.selected_idx)
        w = self.top4_widgets[idx]
        if focused:
            w["card"].config(highlightbackground=COR["azul_focus"], highlightcolor=COR["azul_focus"], highlightthickness=2)
        else:
            border = COR["azul_primary"] if is_sel else COR["borda"]
            w["card"].config(highlightbackground=border, highlightcolor=COR["azul_focus"], highlightthickness=2 if is_sel else 1)

    def _hover_card(self, idx: int, entering: bool):
        if idx >= len(self.top4_widgets):
            return
        is_sel = (idx < len(self.top4) and idx == self.selected_idx)
        if is_sel:
            return
        bg = COR["card_hover"] if entering else COR["panel"]
        w = self.top4_widgets[idx]
        w["card"].config(bg=bg)
        for k in ("hdr", "rank", "tag", "code", "eff", "meta"):
            w[k].config(bg=bg)

    def _set_modo(self, modo: str):
        self.search_mode.set(modo)
        self._atualiza_modo_ui()
        self._atualiza_dados()

    def _atualiza_modo_ui(self):
        modo = self.search_mode.get()
        if modo == "payload":
            self.btn_modo_payload.config(bg=COR["azul_primary"], fg=COR["texto_inv"], highlightbackground=COR["azul_primary"])
            self.btn_modo_cl.config(bg=COR["panel"], fg=COR["texto"], highlightbackground=COR["borda_forte"])
            self.frame_cl_input.pack_forget()
            self.frame_payload_input.pack(fill="x")
        else:
            self.btn_modo_cl.config(bg=COR["azul_primary"], fg=COR["texto_inv"], highlightbackground=COR["azul_primary"])
            self.btn_modo_payload.config(bg=COR["panel"], fg=COR["texto"], highlightbackground=COR["borda_forte"])
            self.frame_payload_input.pack_forget()
            self.frame_cl_input.pack(fill="x")

    def _marca_campo(self, key: str, valido: bool):
        ent = self.entries.get(key)
        if ent is not None:
            ent.config(highlightbackground=COR["borda"] if valido else COR["vermelho"])

    def _f(self, dic, key, default) -> float:
        raw = dic[key].get().strip().replace(",", ".")
        try:
            val = float(raw)
            self._marca_campo(key, True)
            return val
        except ValueError:
            self._marca_campo(key, False)
            return default

    def _i(self, dic, key, default) -> int:
        raw = dic[key].get().strip()
        try:
            val = int(raw)
            self._marca_campo(key, True)
            return val
        except ValueError:
            self._marca_campo(key, False)
            return default

    def _le_wing_3d_base(self) -> pipeline.Wing3DParams:
        return pipeline.Wing3DParams(
            span_mm=max(100.0, self._f(self.vars_3d, "span_mm", 5000.0)),
            root_chord_mm=max(50.0, self._f(self.vars_3d, "root_chord_mm", 1200.0)),
            tip_chord_mm=max(20.0, self._f(self.vars_3d, "tip_chord_mm", 700.0)),
            tip_twist_deg=self._f(self.vars_3d, "tip_twist_deg", 0.0),
            wing_sweep_deg=self._f(self.vars_3d, "wing_sweep_deg", 0.0),
            wing_dihedral_deg=self._f(self.vars_3d, "wing_dihedral_deg", 0.0),
            tip_chanfer_deg=self._f(self.vars_3d, "tip_chanfer_deg", 0.0),
            target_section_size_mm=max(20.0, self._f(self.vars_3d, "section_size_mm", 100.0)),
            voxel_size_mm=max(0.5, self._f(self.vars_3d, "voxel_size_mm", 1.0)),
            shell_thickness_mm=max(0.0, self._f(self.vars_3d, "shell_thickness_mm", 0.0)),
            export_voxel_mesh=bool(self.export_voxel_mesh.get()),
            elliptical_transition=bool(self.elliptical_transition.get()),
            rounded_tip_cap=bool(self.rounded_tip_cap.get()),
            tip_cap_radius_mm=max(0.0, self._f(self.vars_3d, "tip_cap_radius_mm", 20.0)),
        )

    def _le_wing_3d(self) -> pipeline.Wing3DParams:
        params = self._le_wing_3d_base()
        if self.custom_sections and len(self.custom_sections) >= 2:
            params.custom_sections = list(self.custom_sections)
        return params

    # ----------------------------------------------------------
    # GERENCIAMENTO DAS ESTAÇÕES / SEÇÕES DA ASA
    # ----------------------------------------------------------

    def _recalcular_secoes_base(self, redraw: bool = True):
        base_params = self._le_wing_3d_base()
        self.custom_sections = pipeline.generate_wing_sections(base_params)
        if self.selected_section_idx >= len(self.custom_sections):
            self.selected_section_idx = max(0, len(self.custom_sections) - 1)
        self._atualiza_ui_secoes()
        if redraw:
            self._agenda_preview_3d()

    def _format_sec_label(self, idx: int, sec: pipeline.WingSection, total: int) -> str:
        tag = " [Raiz]" if idx == 0 else (" [Ponta]" if idx == total - 1 else "")
        return f"#{idx + 1}/{total} · Z={sec.z_mm:.0f}mm · c={sec.chord_mm:.0f}mm{tag}"

    def _atualiza_ui_secoes(self):
        if not self.custom_sections:
            return
        total = len(self.custom_sections)
        self.selected_section_idx = max(0, min(self.selected_section_idx, total - 1))

        opcoes = [self._format_sec_label(i, s, total) for i, s in enumerate(self.custom_sections)]
        self.cmb_secao["values"] = opcoes
        self.cmb_secao.current(self.selected_section_idx)

        sec = self.custom_sections[self.selected_section_idx]
        self._syncing_section_ui = True
        try:
            self.vars_sec["sec_z_mm"].set(f"{sec.z_mm:.1f}")
            self.vars_sec["sec_chord_mm"].set(f"{sec.chord_mm:.1f}")
            self.vars_sec["sec_sweep_x_mm"].set(f"{sec.sweep_x_mm:.1f}")
            self.vars_sec["sec_dihedral_y_mm"].set(f"{sec.dihedral_y_mm:.1f}")
            self.vars_sec["sec_twist_deg"].set(f"{sec.twist_deg:.2f}")
            self.vars_sec["sec_thickness_pct"].set(f"{sec.thickness_scale * 100.0:.0f}")
        finally:
            self._syncing_section_ui = False

    def _ao_selecionar_combo_secao(self):
        idx = self.cmb_secao.current()
        if idx >= 0:
            self.selected_section_idx = idx
            self._atualiza_ui_secoes()
            self._agenda_preview_3d()

    def _nav_secao(self, delta: int):
        if not self.custom_sections:
            return
        self.selected_section_idx = (self.selected_section_idx + delta) % len(self.custom_sections)
        self._atualiza_ui_secoes()
        self._agenda_preview_3d()

    def _inserir_secao(self):
        if len(self.custom_sections) < 2:
            return
        idx = min(self.selected_section_idx, len(self.custom_sections) - 2)
        s_a = self.custom_sections[idx]
        s_b = self.custom_sections[idx + 1]
        nova = pipeline.WingSection(
            z_mm=round(0.5 * (s_a.z_mm + s_b.z_mm), 2),
            chord_mm=round(0.5 * (s_a.chord_mm + s_b.chord_mm), 2),
            sweep_x_mm=round(0.5 * (s_a.sweep_x_mm + s_b.sweep_x_mm), 2),
            dihedral_y_mm=round(0.5 * (s_a.dihedral_y_mm + s_b.dihedral_y_mm), 2),
            twist_deg=round(0.5 * (s_a.twist_deg + s_b.twist_deg), 3),
            thickness_scale=round(0.5 * (s_a.thickness_scale + s_b.thickness_scale), 3),
        )
        self.custom_sections.insert(idx + 1, nova)
        self.selected_section_idx = idx + 1
        self._atualiza_ui_secoes()
        self._agenda_preview_3d()

    def _remover_secao(self):
        if len(self.custom_sections) <= 2:
            return
        del self.custom_sections[self.selected_section_idx]
        self.selected_section_idx = min(self.selected_section_idx, len(self.custom_sections) - 1)
        self._atualiza_ui_secoes()
        self._agenda_preview_3d()

    def _ao_editar_secao_individual(self):
        if self._resetando or self._syncing_section_ui or not self.custom_sections:
            return
        idx = self.selected_section_idx
        sec = self.custom_sections[idx]
        sec.z_mm = max(0.0, self._f(self.vars_sec, "sec_z_mm", sec.z_mm))
        sec.chord_mm = max(5.0, self._f(self.vars_sec, "sec_chord_mm", sec.chord_mm))
        sec.sweep_x_mm = self._f(self.vars_sec, "sec_sweep_x_mm", sec.sweep_x_mm)
        sec.dihedral_y_mm = self._f(self.vars_sec, "sec_dihedral_y_mm", sec.dihedral_y_mm)
        sec.twist_deg = self._f(self.vars_sec, "sec_twist_deg", sec.twist_deg)
        thick_pct = max(10.0, min(400.0, self._f(self.vars_sec, "sec_thickness_pct", sec.thickness_scale * 100.0)))
        sec.thickness_scale = thick_pct / 100.0

        total = len(self.custom_sections)
        opcoes = [self._format_sec_label(i, s, total) for i, s in enumerate(self.custom_sections)]
        self.cmb_secao["values"] = opcoes
        self.var_sec_combo.set(opcoes[idx])
        self._agenda_preview_3d()

    # ----------------------------------------------------------
    # LEITURA DE PARÂMETROS & CÁLCULOS DINÂMICOS
    # ----------------------------------------------------------

    def _monta_cond_cfg(self):
        w3d = self._le_wing_3d()
        chord_m = w3d.root_chord_mm / 1000.0
        altitude = self._f(self.vars_voo, "altitude", 1500.0)
        velocity = max(1.0, self._f(self.vars_voo, "velocity", 60.0))
        area_m2 = env.wing_area_m2(w3d.span_mm, w3d.root_chord_mm, w3d.tip_chord_mm)
        modo = self.search_mode.get()

        payload_kg = self._f(self.vars_voo, "payload_kg", 120.0)
        cond = env.FlightConditions(altitude=altitude, velocity=velocity, target_cl=0.8, chord_size=chord_m)

        if modo == "payload":
            req_cl = env.required_cl(payload_kg, cond.rho, velocity, area_m2)
            target_cl = req_cl
        else:
            target_cl = self._f(self.vars_voo, "target_cl", 0.8)
            req_cl = target_cl
        cond.target_cl = target_cl

        try:
            espessuras = [int(e.strip()) for e in self.vars_busca["espessuras"].get().split(",") if e.strip()]
            if not espessuras:
                espessuras = [8, 10, 12, 15, 18]
            self._marca_campo("espessuras", True)
        except ValueError:
            espessuras = [8, 10, 12, 15, 18]
            self._marca_campo("espessuras", False)

        cd_min_val = self._f(self.vars_filtros, "cd_min", 0.0)
        eff_max_val = self._f(self.vars_filtros, "eff_max", 0.0)

        cfg = {
            "search_mode":  modo,
            "payload_kg":   payload_kg if modo == "payload" else None,
            "required_cl":  req_cl,
            "wing_area_m2": area_m2,
            "cl_tolerance": self._f(self.vars_busca, "cl_tolerance", 0.15),
            "camber_max":   self._i(self.vars_busca, "camber_max", 6),
            "espessuras":   espessuras,
            "cd_min":       cd_min_val if cd_min_val > 0 else env.min_Cd(cond.reynolds),
            "eff_max":      eff_max_val if eff_max_val > 0 else env.max_efficiency(cond.reynolds),
            "alpha_start":  self._f(self.vars_busca, "alpha_start", 0.0),
            "alpha_end":    self._f(self.vars_busca, "alpha_end", 0.0),
            "alpha_step":   self._f(self.vars_busca, "alpha_step", 0.0),
            "n_panels":     self._i(self.vars_busca, "n_panels", 500),
            "n_threads":    self._i(self.vars_busca, "n_threads", 6),
            "n_ITER":       self._i(self.vars_busca, "n_iterations", 200),
        }
        return cond, cfg, w3d

    def _atualiza_dados(self):
        if self._resetando:
            return
        try:
            cond, cfg, w3d = self._monta_cond_cfg()
            self.lbl_re.config(text=f"{cond.reynolds:,.0f}")
            self.lbl_mach.config(text=f"{cond.mach:.4f}")
            self.lbl_rho.config(text=f"{cond.rho:.4f}")
            self.lbl_area.config(text=f"{cfg['wing_area_m2']:.2f} m²")
            if cfg["search_mode"] == "payload":
                self.lbl_clreq.config(text=f"{cfg['required_cl']:.4f}")
            else:
                self.lbl_clreq.config(text=f"{cond.target_cl:.3f} (alvo)")
        except Exception:
            self.lbl_re.config(text="erro")

    def _sincroniza_plano_forma(self, key: str):
        if key not in ("span_mm", "root_chord_mm", "tip_chord_mm", "taper_ratio", "aspect_ratio"):
            return
        cr = max(5.0, self._f(self.vars_3d, "root_chord_mm", 1200.0))
        ct = max(2.0, self._f(self.vars_3d, "tip_chord_mm", 700.0))
        span = max(10.0, self._f(self.vars_3d, "span_mm", 5000.0))

        self._syncing_planform = True
        try:
            if key == "taper_ratio":
                tr = max(pipeline.TAPER_RATIO_MIN, min(pipeline.TAPER_RATIO_MAX, self._f(self.vars_3d, "taper_ratio", ct / cr)))
                ct = max(2.0, cr * tr)
                ar = (2.0 * span) / (cr + ct)
                self.vars_3d["tip_chord_mm"].set(f"{ct:.1f}")
                self.vars_3d["aspect_ratio"].set(f"{ar:.2f}")
            elif key == "aspect_ratio":
                ar = max(pipeline.ASPECT_RATIO_MIN, min(pipeline.ASPECT_RATIO_MAX, self._f(self.vars_3d, "aspect_ratio", (2.0 * span) / (cr + ct))))
                span = max(10.0, 0.5 * ar * (cr + ct))
                self.vars_3d["span_mm"].set(f"{span:.1f}")
            else:
                tr = ct / cr
                ar = (2.0 * span) / (cr + ct)
                self.vars_3d["taper_ratio"].set(f"{tr:.3f}")
                self.vars_3d["aspect_ratio"].set(f"{ar:.2f}")
        finally:
            self._syncing_planform = False

    def _ao_editar_3d(self, key: str = ""):
        if self._resetando or self._syncing_planform:
            return
        self._sincroniza_plano_forma(key)
        if key not in ("voxel_size_mm", "shell_thickness_mm", "tip_chanfer_deg", "tip_cap_radius_mm", "rounded_tip_cap"):
            self._recalcular_secoes_base(redraw=False)
        self._atualiza_dados()
        self._agenda_preview_3d()

    def _agenda_preview_3d(self):
        if self._debounce_3d_id is not None:
            self.root.after_cancel(self._debounce_3d_id)
        self._debounce_3d_id = self.root.after(160, self._dispara_preview_3d)

    def _dispara_preview_3d(self):
        self._debounce_3d_id = None
        code = self.top4[self.selected_idx][0] if self.top4 else "2412"
        self._desenha_3d_preview(code)

    # ----------------------------------------------------------
    # EXECUÇÃO DO PROCESSO DE OTIMIZAÇÃO
    # ----------------------------------------------------------

    def _set_3d_buttons_state(self, state: str):
        self.btn_3d.config(state=state)
        self.btn_tb_3d.config(state=state)

    def _cancelar_analise(self):
        if self.analisando:
            self.cancel_event.set()
            self.lbl_status.config(text="Cancelando otimização...")

    def _iniciar_analise(self):
        if self.analisando:
            self._cancelar_analise()
            return
        if self.gerando_3d:
            return
        if not engine.XFOIL_PATH.exists():
            messagebox.showerror("xfoil.exe não encontrado", f"Coloque o xfoil.exe em:\n{engine.XFOIL_PATH}")
            return

        try:
            cond, cfg, w3d = self._monta_cond_cfg()
        except Exception as e:
            messagebox.showerror("Erro nos parâmetros", str(e))
            return

        self.analisando = True
        self.cancel_event.clear()
        self.btn_tb_exec.config(text="⏹  Cancelar (Esc)")
        self._set_3d_buttons_state("disabled")
        self.progresso["value"] = 0
        self._set_badge("● OTIMIZANDO...", COR["amarelo"])
        self.lbl_status.config(text="Executando XFOIL na matriz NACA...")

        threading.Thread(
            target=self._thread_analise,
            args=(cond, cfg, w3d),
            daemon=True,
        ).start()
        self.root.after(80, self._checa_fila)

    def _thread_analise(self, cond, cfg, w3d):
        def _prog(done, total, code, _res):
            self.fila.put(("prog", done, total, code))

        try:
            best_code, result, top4 = optimizer.run(
                cond, cfg, progress_callback=_prog, cancel_event=self.cancel_event
            )
            if self.cancel_event.is_set():
                self.fila.put(("cancelado",))
            else:
                self.fila.put(("ok", best_code, result, top4, cond, cfg, w3d))
        except Exception as e:
            self.fila.put(("erro", str(e)))

    def _checa_fila(self):
        try:
            while True:
                msg = self.fila.get_nowait()
                kind = msg[0]

                if kind == "prog":
                    _, done, total, code = msg
                    pct = (done / max(1, total)) * 100.0
                    self.progresso["value"] = pct
                    self.lbl_status.config(text=f"Analisando perfil NACA {code} ({done}/{total})...")
                elif kind == "cancelado":
                    self.analisando = False
                    self.btn_tb_exec.config(text="▶  Executar Otimização", state="normal")
                    self._set_3d_buttons_state("normal")
                    self._set_badge("● CANCELADO", COR["amarelo"])
                    self.lbl_status.config(text="Otimização cancelada.")
                    return
                elif kind == "erro":
                    self.analisando = False
                    self.btn_tb_exec.config(text="▶  Executar Otimização", state="normal")
                    self._set_3d_buttons_state("normal")
                    self._set_badge("● ERRO", COR["vermelho"])
                    self.lbl_status.config(text=f"Erro: {msg[1]}")
                    messagebox.showerror("Erro na análise", msg[1])
                    return
                elif kind == "ok":
                    _, best_code, result, top4, cond, cfg, w3d = msg
                    self.analisando = False
                    self.btn_tb_exec.config(text="▶  Executar Otimização", state="normal")
                    self._set_3d_buttons_state("normal")
                    if result is None or not top4:
                        self._set_badge("● SEM RESULTADO", COR["amarelo"])
                        self.lbl_status.config(text="Nenhum perfil atendeu aos critérios.")
                        messagebox.showwarning("Sem resultado", "Nenhum perfil passou nos critérios de sustentação ou tolerância.")
                        return

                    self.top4 = top4
                    self.cond_atual = cond
                    self.cfg_atual = cfg
                    self._atualiza_cards_top4()
                    self._selecionar_asa(0)
                    self.progresso["value"] = 100
                    self.lbl_status.config(text=f"Otimização finalizada. Melhor perfil: NACA {best_code}")

                    if self.auto_pipeline.get():
                        self._executar_pipeline_3d(0, w3d)
                    else:
                        self._set_badge("● CONCLUÍDO", COR["verde"])
                    return
                elif kind == "3d_log":
                    self.lbl_log.config(text=msg[1])
                elif kind == "3d_done":
                    _, ok, out_msg = msg
                    self.gerando_3d = False
                    self._set_3d_buttons_state("normal")
                    if ok:
                        self._set_badge("● PIPELINE CONCLUÍDA", COR["verde"])
                        self.lbl_log.config(text=out_msg)
                    else:
                        self._set_badge("● ERRO 3D", COR["vermelho"])
                        first_line = out_msg.splitlines()[0] if out_msg else "Falha no Módulo 2."
                        self.lbl_log.config(text=first_line)
                        messagebox.showerror("Falha no Módulo 2 (PicoGK)", out_msg)
                    return
        except queue.Empty:
            pass

        if self.analisando or self.gerando_3d:
            self.root.after(80, self._checa_fila)

    # ----------------------------------------------------------
    # ATUALIZAÇÃO DOS RESULTADOS & PLOTS
    # ----------------------------------------------------------

    def _atualiza_cards_top4(self):
        for i in range(4):
            w = self.top4_widgets[i]
            if i < len(self.top4):
                code, res = self.top4[i]
                w["code"].config(text=f"NACA {code}")
                w["eff"].config(text=f"CL/CD {res['efficiency']:.1f}")
                lift_txt = f" | {res['lift_kg']:.0f} kgf" if "lift_kg" in res else ""
                w["meta"].config(text=f"CL {res['cl']:.3f} | CD {res['cd']:.4f} | α {res['alpha_opt']:.1f}°{lift_txt}")
            else:
                w["code"].config(text="—")
                w["eff"].config(text="CL/CD: —")
                w["meta"].config(text="Sem candidato")

    def _selecionar_asa(self, idx: int):
        if idx >= len(self.top4):
            return
        self.selected_idx = idx

        for i, w in enumerate(self.top4_widgets):
            is_sel = (i == idx)
            bg = COR["azul_soft"] if is_sel else COR["panel"]
            border = COR["azul_primary"] if is_sel else COR["borda"]
            w["card"].config(bg=bg, highlightbackground=border, highlightthickness=2 if is_sel else 1)
            w["hdr"].config(bg=bg)
            w["rank"].config(bg=bg)
            w["tag"].config(bg=bg, text="SELECIONADA" if is_sel else "")
            w["code"].config(bg=bg)
            w["eff"].config(bg=bg)
            w["meta"].config(bg=bg)

        code, res = self.top4[idx]
        self.kpi_labels["code"].config(text=f"NACA {code}", fg=COR["azul_primary"])
        self.kpi_labels["cl"].config(text=f"{res['cl']:.4f}")
        self.kpi_labels["cd"].config(text=f"{res['cd']:.5f}")
        self.kpi_labels["eff"].config(text=f"{res['efficiency']:.2f}", fg=COR["verde"])
        self.kpi_labels["alpha"].config(text=f"{res['alpha_opt']:.1f}°")
        if "lift_kg" in res:
            self.kpi_labels["lift"].config(text=f"{res['lift_kg']:.1f} kgf")
        else:
            self.kpi_labels["lift"].config(text="Modo CL Fixo")

        x, y = engine.nacaGenerator(code, n_points=255)
        self._desenha_perfil_2d(x, y, code, res)
        self._desenha_3d_preview(code)

    def _desenha_perfil_2d(self, x, y, code: str, res: dict):
        self.ax_2d.clear()
        self.fig_2d.patch.set_facecolor(COR["surface"])
        self.ax_2d.set_facecolor(COR["surface"])
        self.ax_2d.plot(x, y, color=COR["azul_primary"], linewidth=2.2, label=f"Perfil NACA {code}")
        self.ax_2d.fill(x, y, alpha=0.15, color=COR["azul_primary"])

        # Linha de corda e linha de curvatura média (camber)
        self.ax_2d.plot([0.0, 1.0], [0.0, 0.0], color=COR["borda_forte"], linewidth=1.0, linestyle=":", label="Linha de Corda (x/c)")
        mid = len(x) // 2
        x_u, y_u = x[:mid + 1][::-1], y[:mid + 1][::-1]
        x_l, y_l = x[mid:], y[mid:]
        if len(x_u) == len(x_l):
            self.ax_2d.plot(
                (x_u + x_l) * 0.5, (y_u + y_l) * 0.5,
                color=COR["verde"], linewidth=1.4, linestyle="--", alpha=0.9, label="Linha de Curvatura (Camber)"
            )

        t_pct = int(code[2:4])
        m_pct = int(code[0])
        p_dec = int(code[1]) * 10
        self.ax_2d.text(
            0.02, 0.92,
            f"Espessura máx: {t_pct}%  |  Camber: {m_pct}% em {p_dec}% c  |  Cm: {res.get('cm', 0.0):.3f}",
            transform=self.ax_2d.transAxes, color=COR["texto_sec"], fontsize=8, fontweight="bold"
        )

        self.ax_2d.update_datalim([(-0.05, -0.25), (1.05, 0.28)])
        self.ax_2d.set_xlim(-0.05, 1.05)
        self.ax_2d.set_aspect("equal", adjustable="datalim")
        self.ax_2d.autoscale_view(scalex=False, scaley=True)
        self.ax_2d.grid(True, alpha=0.35, color=COR["borda"], linestyle="-")
        self.ax_2d.set_xlabel("Posição Normalizada ao Longo da Corda (x/c)", color=COR["texto_sec"], fontsize=8, labelpad=4)
        self.ax_2d.set_ylabel("Espessura Relativa (y/c)", color=COR["texto_sec"], fontsize=8, labelpad=2)
        self.ax_2d.tick_params(colors=COR["texto_sec"], labelsize=8)
        self.ax_2d.legend(loc="lower right", facecolor=COR["panel"], edgecolor=COR["borda"], labelcolor=COR["texto"], fontsize=8)
        for sp in self.ax_2d.spines.values():
            sp.set_visible(True)
            sp.set_edgecolor(COR["borda"])
        self.ax_2d.set_title(
            f"Perfil Aerodinâmico NACA {code}  |  CL={res['cl']:.3f}  CD={res['cd']:.4f}  CL/CD={res['efficiency']:.1f}  α={res['alpha_opt']:.1f}°",
            color=COR["texto"], fontsize=9, fontweight="bold", pad=8
        )
        self.fig_2d.subplots_adjust(left=0.12, right=0.97, top=0.90, bottom=0.13)
        self.canvas_2d.draw_idle()

    def _limpa_grafico_2d(self):
        self.ax_2d.clear()
        self.ax_2d.set_aspect("auto")
        self.fig_2d.patch.set_facecolor(COR["surface"])
        self.ax_2d.set_facecolor(COR["surface"])
        for sp in self.ax_2d.spines.values():
            sp.set_visible(False)
        self.ax_2d.text(
            0.5, 0.52, "Execute a Otimização para Visualizar o Perfil Selecionado",
            transform=self.ax_2d.transAxes, ha="center", va="center",
            color=COR["texto"], fontsize=10, fontweight="bold"
        )
        self.ax_2d.text(
            0.5, 0.42, "Os perfis serão avaliados no XFOIL e exibidos em alta resolução.",
            transform=self.ax_2d.transAxes, ha="center", va="center",
            color=COR["texto_dim"], fontsize=8
        )
        self.ax_2d.set_xticks([])
        self.ax_2d.set_yticks([])
        self.fig_2d.subplots_adjust(left=0.0, right=1.0, top=1.0, bottom=0.0)
        self.canvas_2d.draw_idle()

    def _estiliza_eixo_3d(self):
        for axis in (self.ax_3d.xaxis, self.ax_3d.yaxis, self.ax_3d.zaxis):
            axis.pane.set_facecolor(COR["panel"])
            axis.pane.set_edgecolor(COR["borda"])
            axis.pane.set_alpha(0.8)
            axis._axinfo["grid"]["color"] = COR["borda"]
            axis._axinfo["grid"]["linewidth"] = 0.6

    def _desenha_3d_preview(self, code: str):
        try:
            w3d = self._le_wing_3d()
            x, y = engine.nacaGenerator(code, n_points=120)
            Xg, Yg, Zg = pipeline.build_wing_preview_mesh(x, y, w3d, n_sections=14, n_profile_pts=60)

            self.ax_3d.clear()
            self.fig_3d.patch.set_facecolor(COR["surface"])
            self.ax_3d.set_facecolor(COR["surface"])
            self._estiliza_eixo_3d()

            # Superfície com tonalidade azul Dark Aerospace CAD e arestas nítidas
            self.ax_3d.plot_surface(
                Xg, Zg, Yg,
                color=COR["azul_primary"], alpha=0.85, edgecolor=COR["azul_hover"], linewidth=0.25, antialiased=True
            )

            # Destaca em verde a estação de controle selecionada
            if self.custom_sections and 0 <= self.selected_section_idx < min(len(self.custom_sections), Xg.shape[0]):
                si = self.selected_section_idx
                self.ax_3d.plot(
                    Xg[si, :], Zg[si, :], Yg[si, :],
                    color=COR["verde"], linewidth=2.0, zorder=10
                )
            self.ax_3d.set_xlabel("Corda X (mm)", color=COR["texto_sec"], fontsize=8, labelpad=4)
            self.ax_3d.set_ylabel("Envergadura Z (mm)", color=COR["texto_sec"], fontsize=8, labelpad=4)
            self.ax_3d.set_zlabel("Diedro / Esp. Y (mm)", color=COR["texto_sec"], fontsize=8, labelpad=4)
            self.ax_3d.tick_params(colors=COR["texto_sec"], labelsize=7, pad=1)
            self.ax_3d.set_title(
                f"Modelo Tridimensional — NACA {code}  |  b={w3d.span_mm:.0f} mm · c={w3d.root_chord_mm:.0f}→{w3d.tip_chord_mm:.0f} mm",
                color=COR["texto"], fontsize=9, fontweight="bold", pad=4
            )

            max_range = max(Xg.max() - Xg.min(), Zg.max() - Zg.min(), 1.0) / 2.0
            mid_x = (Xg.max() + Xg.min()) / 2.0
            mid_z = (Zg.max() + Zg.min()) / 2.0
            mid_y = (Yg.max() + Yg.min()) / 2.0
            self.ax_3d.set_xlim(mid_x - max_range, mid_x + max_range)
            self.ax_3d.set_ylim(mid_z - max_range, mid_z + max_range)
            self.ax_3d.set_zlim(mid_y - max_range * 0.4, mid_y + max_range * 0.4)
            self.ax_3d.view_init(elev=26, azim=-48)
            self.fig_3d.subplots_adjust(left=0.0, right=0.95, bottom=0.0, top=0.93)
            self.canvas_3d.draw_idle()
        except Exception:
            pass

    # ----------------------------------------------------------
    # EXPORTAÇÃO & PIPELINE 3D
    # ----------------------------------------------------------

    def _exportar(self, tipo: str):
        if not self.top4 or self.cond_atual is None:
            messagebox.showwarning("Sem resultado", "Execute a otimização antes de exportar dados.")
            return

        code, res = self.top4[self.selected_idx]
        x, y = engine.nacaGenerator(code, n_points=255)

        if tipo == "all":
            pasta = filedialog.askdirectory(title="Selecione a pasta para exportação do pacote 2D")
            if not pasta:
                return
            out = Path(pasta)
            dat_p = engine.export_dat(x, y, code, out)
            engine.export_svg(x, y, code, out)
            engine.export_json(code, res, self.cond_atual, dat_p, out, extra_cfg=self.cfg_atual)
            engine.export_plot(x, y, code, res, out)
            messagebox.showinfo("Exportado com Sucesso", f"Pacote 2D completo de NACA {code} salvo em:\n{out}")
            return

        ext_map = {"svg": [("SVG", "*.svg")], "dat": [("DAT", "*.dat")], "json": [("JSON", "*.json")]}
        def_map = {"svg": f"naca_{code}.svg", "dat": f"naca_{code}.dat", "json": f"naca_{code}_result.json"}
        caminho = filedialog.asksaveasfilename(defaultextension=f".{tipo}", filetypes=ext_map[tipo], initialfile=def_map[tipo])
        if not caminho:
            return
        target_path = Path(caminho)
        if tipo == "svg":
            saved = engine.export_svg(x, y, code, target_path)
        elif tipo == "dat":
            saved = engine.export_dat(x, y, code, target_path)
        else:
            saved = engine.export_json(code, res, self.cond_atual, Path(f"naca_{code}.dat"), target_path, extra_cfg=self.cfg_atual)
        messagebox.showinfo("Exportado com Sucesso", f"Arquivo NACA {code} salvo em:\n{saved}")

    def _gerar_3d_selecionada(self):
        if not self.top4 or self.cond_atual is None:
            messagebox.showwarning("Sem asa selecionada", "Execute a otimização e selecione uma asa antes de gerar o STL.")
            return
        self._executar_pipeline_3d(self.selected_idx, self._le_wing_3d())

    def _executar_pipeline_3d(self, idx: int, w3d: pipeline.Wing3DParams):
        if self.gerando_3d or self.analisando:
            return
        code, res = self.top4[idx]
        out = pipeline.DEFAULT_OUTPUT_DIR
        out.mkdir(exist_ok=True)
        x, y = engine.nacaGenerator(code, n_points=255)
        dat_path = engine.export_dat(x, y, code, out)
        engine.export_svg(x, y, code, out)
        engine.export_json(code, res, self.cond_atual, dat_path, out, extra_cfg=self.cfg_atual)
        stl_path = out / f"wing_naca_{code}.stl"

        self.gerando_3d = True
        self._set_3d_buttons_state("disabled")
        self._set_badge("● GERANDO STL 3D...", COR["amarelo"])
        self.lbl_log.config(text=f"[PicoGK] Gerando malha STL para NACA {code}...")

        def _worker():
            ok, _stl, msg = pipeline.run_3d_generator(
                dat_path, stl_path, w3d,
                log_callback=lambda line: self.fila.put(("3d_log", line)),
            )
            self.fila.put(("3d_done", ok, msg))

        threading.Thread(target=_worker, daemon=True).start()
        self.root.after(80, self._checa_fila)

    def _set_badge(self, txt: str, cor: str):
        self.badge_pipeline.config(text=txt, fg=cor)

    def _resetar_padrao(self):
        self._resetando = True
        try:
            for k, v in [("altitude", "1500"), ("velocity", "60"), ("payload_kg", "120"), ("target_cl", "0.8")]:
                self.vars_voo[k].set(v)
            for k, v in [
                ("span_mm", "5000"), ("root_chord_mm", "1200"), ("tip_chord_mm", "700"),
                ("taper_ratio", "0.583"), ("aspect_ratio", "5.26"),
                ("wing_sweep_deg", "15"), ("tip_twist_deg", "-3"), ("wing_dihedral_deg", "2"),
                ("section_size_mm", "250"), ("voxel_size_mm", "2.5"), ("shell_thickness_mm", "0"),
                ("tip_chanfer_deg", "0"), ("tip_cap_radius_mm", "60"),
            ]:
                self.vars_3d[k].set(v)
            self.export_voxel_mesh.set(False)
            self.elliptical_transition.set(True)
            self.rounded_tip_cap.set(True)
            self.selected_section_idx = 0
            self._recalcular_secoes_base(redraw=False)
            for k, v in [
                ("cl_tolerance", "0.15"), ("camber_max", "6"), ("espessuras", "8,10,12,15,18"),
                ("alpha_start", "-2"), ("alpha_end", "12"), ("alpha_step", "0.5"),
                ("n_panels", "240"), ("n_iterations", "100"), ("n_threads", "4"),
            ]:
                self.vars_busca[k].set(v)
            self.vars_filtros["cd_min"].set("0")
            self.vars_filtros["eff_max"].set("0")
        finally:
            self._resetando = False

        self._atualiza_dados()
        code = self.top4[self.selected_idx][0] if self.top4 else "2412"
        self._desenha_3d_preview(code)
        self.lbl_status.config(text="Configurações restauradas para os padrões recomendados.")

    def _mostrar_sobre(self):
        messagebox.showinfo(
            "Sobre WingLabs Studio",
            "WingLabs Studio — Otimizador 2D & Gerador 3D de Asas\n"
            "Arquitetura inspirada no OpenRocket com conformidade de acessibilidade WCAG 2.1 AA.\n\n"
            "Módulos:\n"
            "• Aerodinâmica 2D com resolvedor XFOIL\n"
            "• Modelagem Alar Tridimensional via PicoGK (.STL)"
        )

    def _ao_fechar(self):
        if self._debounce_3d_id is not None:
            try:
                self.root.after_cancel(self._debounce_3d_id)
            except Exception:
                pass
            self._debounce_3d_id = None
        if self.analisando or self.gerando_3d:
            if not messagebox.askyesno("Processo em Andamento", "Uma simulação ou geração 3D está em execução. Deseja cancelar e fechar?"):
                return
        plt.close("all")
        self.root.destroy()


def main():
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    root = tk.Tk()
    WingLabsGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
