from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from winglabs.aero import naca_tester as NacaTester
from winglabs.aero import optimizer
from winglabs.aero import xfoil_engine
from winglabs.core import environment as env
from winglabs.core import naca as ng
from winglabs.core import pipeline


class TestWingLabsCore(unittest.TestCase):
    def test_naca_generator_symmetric_0012(self):
        x, y = ng.generator("0012", 101)
        self.assertEqual(len(x), 201)
        self.assertEqual(len(y), 201)
        # Perfil simétrico: média de y próxima de zero e extremos em [0, 1]
        self.assertAlmostEqual(float(np.min(x)), 0.0, places=5)
        self.assertAlmostEqual(float(np.max(x)), 1.0, places=5)
        self.assertAlmostEqual(float(np.mean(y)), 0.0, places=4)
        # Espessura máxima ~12% da corda (y_max - y_min ≈ 0.12)
        thickness = float(np.max(y) - np.min(y))
        self.assertAlmostEqual(thickness, 0.12, delta=0.005)

    def test_naca_generator_cambered_2412(self):
        x, y = ng.generator("2412", 120)
        self.assertEqual(len(x), 239)
        self.assertGreater(float(np.max(y)), abs(float(np.min(y))))

    def test_isa_and_flight_conditions(self):
        cond = env.FlightConditions(altitude=1500.0, velocity=60.0, target_cl=0.8, chord_size=1.2)
        self.assertGreater(cond.rho, 0.9)
        self.assertLess(cond.rho, 1.25)
        self.assertGreater(cond.reynolds, 3_000_000)
        self.assertGreater(cond.mach, 0.1)
        self.assertLess(cond.mach, 0.3)

    def test_wing_area_and_required_cl(self):
        area = env.wing_area_m2(5000.0, 1200.0, 700.0)
        self.assertAlmostEqual(area, 4.75, places=4)
        cl_req = env.required_cl(payload_kg=120.0, rho=1.0581, velocity=60.0, area_m2=area)
        self.assertAlmostEqual(cl_req, 0.1301, places=3)
        with self.assertRaises(ValueError):
            env.required_cl(120.0, 0.0, 60.0, area)

    def test_select_best_polar_point_payload_and_target_cl(self):
        cond = env.FlightConditions(altitude=1500.0, velocity=60.0, target_cl=0.5, chord_size=1.2)
        polar = [
            {"alpha": 0.0, "cl": 0.25, "cd": 0.0070, "cm": -0.05},
            {"alpha": 3.0, "cl": 0.52, "cd": 0.0065, "cm": -0.05},
            {"alpha": 6.0, "cl": 0.85, "cd": 0.0150, "cm": -0.06},
        ]
        # Modo payload com required_cl = 0.40 e área 4.75 m²
        best_payload = xfoil_engine.select_best_polar_point(
            polar, cond, {"search_mode": "payload", "required_cl": 0.40, "wing_area_m2": 4.75}
        )
        self.assertIsNotNone(best_payload)
        self.assertEqual(best_payload["alpha_opt"], 3.0)
        self.assertIn("lift_kg", best_payload)

        # Modo target_cl com tolerância 0.05 em torno de 0.5
        best_cl = xfoil_engine.select_best_polar_point(
            polar, cond, {"search_mode": "target_cl", "cl_tolerance": 0.05}
        )
        self.assertIsNotNone(best_cl)
        self.assertEqual(best_cl["alpha_opt"], 3.0)

    def test_valida_resultado_handles_none_defaults(self):
        cond = env.FlightConditions(altitude=1500.0, velocity=60.0, target_cl=0.8, chord_size=1.2)
        res_ok = {"cl": 0.8, "cd": 0.0085, "efficiency": 94.1}
        # Mesmo se cd_min e eff_max não estiverem em cfg, não deve lançar TypeError
        self.assertTrue(NacaTester._valida_resultado(res_ok, {}, cond))
        res_unphysical = {"cl": 0.8, "cd": 0.0001, "efficiency": 8000.0}
        self.assertFalse(NacaTester._valida_resultado(res_unphysical, {}, cond))

    def test_exporters_respect_custom_file_path_and_directory(self):
        cond = env.FlightConditions(altitude=1500.0, velocity=60.0, target_cl=0.8, chord_size=1.2)
        res = {"alpha_opt": 4.5, "cl": 0.82, "cd": 0.0081, "cm": -0.09, "efficiency": 101.2, "lift_n": 1500.0, "lift_kg": 152.9}
        x, y = ng.generator("2412", 60)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            # Caminho personalizado (ex.: retornado por asksaveasfilename)
            custom_svg = tmp_dir / "minha_asa_custom.svg"
            custom_dat = tmp_dir / "minha_asa_custom.dat"
            custom_json = tmp_dir / "minha_asa_custom.json"
            custom_png = tmp_dir / "minha_asa_custom.png"

            self.assertEqual(xfoil_engine.export_svg(x, y, "2412", custom_svg), custom_svg)
            self.assertEqual(xfoil_engine.export_dat(x, y, "2412", custom_dat), custom_dat)
            self.assertEqual(xfoil_engine.export_json("2412", res, cond, custom_dat, custom_json), custom_json)
            self.assertEqual(xfoil_engine.export_plot(x, y, "2412", res, custom_png), custom_png)

            self.assertTrue(custom_svg.exists())
            self.assertTrue(custom_dat.exists())
            self.assertTrue(custom_json.exists())
            self.assertTrue(custom_png.exists())

            data = json.loads(custom_json.read_text(encoding="utf-8"))
            self.assertEqual(data["naca_code"], "2412")

    def test_build_wing_preview_mesh_vectorized(self):
        x, y = ng.generator("2412", 80)
        params = pipeline.Wing3DParams(span_mm=5000.0, root_chord_mm=1200.0, tip_chord_mm=700.0)
        Xg, Yg, Zg = pipeline.build_wing_preview_mesh(x, y, params, n_sections=14, n_profile_pts=60)
        self.assertEqual(Xg.shape, (15, 60))
        self.assertEqual(Yg.shape, (15, 60))
        self.assertEqual(Zg.shape, (15, 60))
        self.assertAlmostEqual(float(Zg.min()), 0.0, places=4)
        self.assertAlmostEqual(float(Zg.max()), 5000.0, places=4)

    def test_twist_pivots_around_quarter_chord_and_3d_config_fields(self):
        # Ponto exato no centro aerodinâmico (x=0.25, y=0.0) deve permanecer fixo sob torção
        x = np.array([0.0, 0.25, 1.0, 0.25])
        y = np.array([0.0, 0.0, 0.0, 0.0])
        p_no_twist = pipeline.Wing3DParams(
            span_mm=1000.0, root_chord_mm=400.0, tip_chord_mm=200.0, tip_twist_deg=0.0
        )
        p_twisted = pipeline.Wing3DParams(
            span_mm=1000.0, root_chord_mm=400.0, tip_chord_mm=200.0, tip_twist_deg=-15.0,
            shell_thickness_mm=3.5, export_voxel_mesh=True,
        )
        X0, Y0, _ = pipeline.build_wing_preview_mesh(x, y, p_no_twist, n_sections=4, n_profile_pts=4)
        Xt, Yt, _ = pipeline.build_wing_preview_mesh(x, y, p_twisted, n_sections=4, n_profile_pts=4)

        # Coluna 1 corresponde a (x=0.25, y=0.0): invariante com a torção em todas as seções
        np.testing.assert_allclose(X0[:, 1], Xt[:, 1], atol=1e-6)
        np.testing.assert_allclose(Y0[:, 1], Yt[:, 1], atol=1e-6)
        # Bordo de ataque (coluna 0, x=0.0) e bordo de fuga (coluna 2, x=1.0) deslocam em sentidos opostos em Y na ponta
        self.assertGreater(Yt[-1, 0], 0.0)
        self.assertLess(Yt[-1, 2], 0.0)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            cfg_path = pipeline.write_3d_config(
                tmp_dir / "naca_2412.dat",
                tmp_dir / "wing.stl",
                p_twisted,
                tmp_dir / "wing3d_config.json",
            )
            payload = json.loads(cfg_path.read_text(encoding="utf-8"))
            self.assertAlmostEqual(payload["shell_thickness_mm"], 3.5)
            self.assertTrue(payload["export_voxel_mesh"])
            self.assertTrue(payload["elliptical_transition"])

    def test_nonlinear_interpolation_and_elliptical_transition(self):
        x = np.array([0.0, 1.0])
        y = np.array([0.0, 0.0])
        p_lin = pipeline.Wing3DParams(
            span_mm=1000.0, root_chord_mm=400.0, tip_chord_mm=200.0,
            tip_twist_deg=0.0, wing_sweep_deg=0.0, elliptical_transition=False,
        )
        p_ellip = pipeline.Wing3DParams(
            span_mm=1000.0, root_chord_mm=400.0, tip_chord_mm=200.0,
            tip_twist_deg=0.0, wing_sweep_deg=0.0, elliptical_transition=True,
        )
        X_lin, _, Z_lin = pipeline.build_wing_preview_mesh(x, y, p_lin, n_sections=10, n_profile_pts=2)
        X_ell, _, Z_ell = pipeline.build_wing_preview_mesh(x, y, p_ellip, n_sections=10, n_profile_pts=2)

        # Agrupamento não-linear concentra estações mais perto da ponta (Z_ell > Z_lin nas estações intermediárias)
        self.assertGreater(float(Z_ell[5, 0]), float(Z_lin[5, 0]))

        # Corda na meia-envergadura na distribuição elíptica é maior que na linear trapezoidal
        chord_mid_lin = float(X_lin[5, 1] - X_lin[5, 0])
        chord_mid_ell = float(X_ell[5, 1] - X_ell[5, 0])
        self.assertGreater(chord_mid_ell, chord_mid_lin)

        # Na ponta (última seção), a transição elíptica truncada converge suavemente para c_tip sem quina
        chord_tip_ell = float(X_ell[-1, 1] - X_ell[-1, 0])
        self.assertAlmostEqual(chord_tip_ell, 200.0, places=4)

    def test_custom_sections_and_rounded_cylindrical_tip_cap(self):
        x, y = ng.generator("0012", 40)
        base_params = pipeline.Wing3DParams(
            span_mm=1000.0, root_chord_mm=300.0, tip_chord_mm=150.0,
            target_section_size_mm=250.0, rounded_tip_cap=True, tip_cap_radius_mm=50.0,
        )
        secs = pipeline.generate_wing_sections(base_params, n_sections=4)
        self.assertEqual(len(secs), 5)
        # Edita manualmente a seção intermediária #2
        secs[2].chord_mm = 420.0
        secs[2].twist_deg = -8.5
        secs[2].thickness_scale = 1.25
        base_params.custom_sections = secs

        Xg, Yg, Zg = pipeline.build_wing_preview_mesh(x, y, base_params, n_sections=4, n_profile_pts=30)
        # 5 seções customizadas + 6 anéis da ponta cilíndrica/elíptica = 11 estações
        self.assertEqual(Xg.shape, (11, 30))
        # Envergadura total se estende de 0 até span_mm + tip_cap_radius_mm (1000 + 50 = 1050 mm)
        self.assertAlmostEqual(float(Zg.min()), 0.0, places=3)
        self.assertAlmostEqual(float(Zg.max()), 1050.0, places=3)
        # No último anel da ponta cilíndrica (Zg = 1050 mm), a espessura Y converge para ~0 (fechamento curvo)
        tip_y_span = float(Yg[-1, :].max() - Yg[-1, :].min())
        root_y_span = float(Yg[0, :].max() - Yg[0, :].min())
        self.assertLess(tip_y_span, root_y_span * 0.05)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            cfg_path = pipeline.write_3d_config(
                tmp_dir / "naca_0012.dat",
                tmp_dir / "wing.stl",
                base_params,
                tmp_dir / "wing3d_config.json",
            )
            payload = json.loads(cfg_path.read_text(encoding="utf-8"))
            self.assertTrue(payload["rounded_tip_cap"])
            self.assertAlmostEqual(payload["tip_cap_radius_mm"], 50.0)
            self.assertEqual(len(payload["custom_sections"]), 5)
            self.assertAlmostEqual(payload["custom_sections"][2]["chord_mm"], 420.0)
            self.assertAlmostEqual(payload["custom_sections"][2]["thickness_scale"], 1.25)

    def test_planform_resolution_precedence_and_3d_config(self):
        """Valida resolução matemática e precedência de afilamento (λ) e alongamento (AR) no Wing3DParams e write_3d_config."""
        # 1. Derivação padrão quando taper_ratio e aspect_ratio não são especificados
        p1 = pipeline.Wing3DParams(span_mm=5000.0, root_chord_mm=1200.0, tip_chord_mm=700.0)
        self.assertAlmostEqual(p1.taper_ratio, 700.0 / 1200.0, places=4)
        self.assertAlmostEqual(p1.aspect_ratio, (2.0 * 5000.0) / (1200.0 + 700.0), places=4)

        # 2. Precedência de taper_ratio sobre tip_chord_mm
        p2 = pipeline.Wing3DParams(span_mm=5000.0, root_chord_mm=1000.0, tip_chord_mm=999.0, taper_ratio=0.5)
        self.assertEqual(p2.taper_ratio, 0.5)
        self.assertEqual(p2.tip_chord_mm, 500.0)

        # 3. Precedência de aspect_ratio sobre span_mm
        p3 = pipeline.Wing3DParams(span_mm=1000.0, root_chord_mm=1000.0, tip_chord_mm=500.0, aspect_ratio=8.0)
        self.assertEqual(p3.aspect_ratio, 8.0)
        self.assertEqual(p3.span_mm, 6000.0)

        # 4. Limites de segurança (clamping) em limites inferiores e superiores
        p_min = pipeline.Wing3DParams(root_chord_mm=1000.0, taper_ratio=0.01, aspect_ratio=0.1)
        self.assertEqual(p_min.taper_ratio, pipeline.TAPER_RATIO_MIN)
        self.assertEqual(p_min.aspect_ratio, pipeline.ASPECT_RATIO_MIN)
        self.assertEqual(p_min.tip_chord_mm, 1000.0 * pipeline.TAPER_RATIO_MIN)

        p_max = pipeline.Wing3DParams(root_chord_mm=1000.0, taper_ratio=5.0, aspect_ratio=100.0)
        self.assertEqual(p_max.taper_ratio, pipeline.TAPER_RATIO_MAX)
        self.assertEqual(p_max.aspect_ratio, pipeline.ASPECT_RATIO_MAX)

        # 5. Exportação JSON em write_3d_config contendo taper_ratio e aspect_ratio
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            cfg_path = pipeline.write_3d_config(
                tmp_dir / "naca.dat",
                tmp_dir / "wing.stl",
                p2,
                tmp_dir / "wing3d_config.json",
            )
            payload = json.loads(cfg_path.read_text(encoding="utf-8"))
            self.assertIn("taper_ratio", payload)
            self.assertIn("aspect_ratio", payload)
            self.assertAlmostEqual(payload["taper_ratio"], 0.5)
            self.assertAlmostEqual(payload["tip_chord_mm"], 500.0)
            self.assertAlmostEqual(payload["aspect_ratio"], (2.0 * 5000.0) / 1500.0, places=4)

    def test_two_stage_optimizer_coarse_to_fine(self):
        from unittest import mock

        cond = env.FlightConditions(altitude=1500.0, velocity=60.0, target_cl=0.8, chord_size=1.2)
        cfg = {
            "search_mode": "target_cl",
            "cl_tolerance": 0.15,
            "camber_max": 2,          # 3 (M=0..2) * 6 (P=2..7) * 2 (T=10,12) = 36 perfis (> 8 -> 2 estágios)
            "espessuras": [10, 12],
            "n_panels": 240,
            "n_ITER": 100,
            "alpha_start": -2.0,
            "alpha_end": 10.0,
            "alpha_step": 0.5,
            "n_threads": 2,
        }

        calls_by_panels: list[int] = []

        def _fake_tester_run(args):
            code, _cond, stage_cfg, _idx, _total = args
            calls_by_panels.append(int(stage_cfg["n_panels"]))
            eff = 80.0 + int(code[0]) * 10.0 + int(code[1])
            return code, {
                "alpha_opt": 3.0,
                "cl": 0.80,
                "cd": 0.0080,
                "cm": -0.05,
                "efficiency": eff,
            }

        with mock.patch("winglabs.aero.naca_tester.run", side_effect=_fake_tester_run):
            best_code, best_res, top4 = optimizer.run(cond, cfg)

        self.assertIsNotNone(best_res)
        self.assertEqual(len(top4), 4)
        # Estágio 1 roda todos os 36 perfis com 120 painéis; Estágio 2 roda apenas o Top 15% (6 perfis) com 240 painéis
        coarse_calls = [p for p in calls_by_panels if p == 120]
        fine_calls = [p for p in calls_by_panels if p == 240]
        self.assertEqual(len(coarse_calls), 36)
        self.assertEqual(len(fine_calls), 6)
        self.assertEqual(best_code, top4[0][0])


class TestWingLabsUILayout(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        from winglabs.ui import app as interface

        self.tk = tk
        self.interface = interface
        self.root = tk.Tk()
        self.gui = interface.WingLabsGUI(self.root)
        self.root.update_idletasks()
        self.root.update()

    def tearDown(self):
        import matplotlib.pyplot as plt

        if self.gui._debounce_3d_id is not None:
            try:
                self.root.after_cancel(self.gui._debounce_3d_id)
            except Exception:
                pass
        plt.close("all")
        try:
            self.root.destroy()
        except Exception:
            pass

    def test_openrocket_layout_structure_and_notebook_tabs(self):
        """Valida inicialização, Toolbar, PanedWindow, Notebook com 4 abas e Statusbar."""
        from tkinter import ttk

        # Toolbar
        self.assertIsInstance(self.gui.btn_tb_exec, ttk.Button)
        self.assertIsInstance(self.gui.btn_tb_reset, ttk.Button)
        self.assertIsInstance(self.gui.btn_tb_3d, ttk.Button)
        self.assertIn("PRONTO", self.gui.badge_pipeline.cget("text"))

        # PanedWindow principal (Painel Esquerdo + Painel Direito)
        self.assertIsInstance(self.gui.paned, ttk.PanedWindow)
        panes = self.gui.paned.panes()
        self.assertEqual(len(panes), 2)
        self.assertEqual(str(self.gui.panel_left), str(panes[0]))
        self.assertEqual(str(self.gui.panel_right), str(panes[1]))

        # Notebook com as 4 abas de configuração OpenRocket
        self.assertIsInstance(self.gui.nb_config, ttk.Notebook)
        tabs = self.gui.nb_config.tabs()
        self.assertEqual(len(tabs), 4)
        tab_titles = [self.gui.nb_config.tab(t, "text").strip() for t in tabs]
        self.assertEqual(
            tab_titles,
            ["1. Voo & Carga", "2. Geometria 3D", "3. Seções Alares", "4. XFOIL & Busca"],
        )

        # Statusbar inferior
        self.assertIsInstance(self.gui.progresso, ttk.Progressbar)
        self.assertTrue(len(self.gui.lbl_status.cget("text")) > 0)

    def test_viewport_modes_and_canvases(self):
        """Valida modos de visualização (split, 2d, 3d) e fundos dos canvases Matplotlib."""
        from tkinter import ttk

        self.assertIsInstance(self.gui.split_pane, ttk.PanedWindow)
        # Modo padrão: split (2D + 3D lado a lado)
        self.assertEqual(len(self.gui.split_pane.panes()), 2)
        self.assertEqual(self.gui.fig_2d.get_facecolor(), self.gui.ax_2d.get_facecolor())
        self.assertEqual(self.gui.fig_3d.get_facecolor(), self.gui.ax_3d.get_facecolor())

        # Alterna para modo apenas 2D
        self.gui._selecionar_view_tab(0)
        self.root.update_idletasks()
        self.assertEqual(len(self.gui.split_pane.panes()), 0)
        self.assertEqual(self.gui.frame_2d.winfo_manager(), "pack")
        self.assertEqual(self.gui.frame_3d.winfo_manager(), "")

        # Alterna para modo apenas 3D
        self.gui._selecionar_view_tab(1)
        self.root.update_idletasks()
        self.assertEqual(self.gui.frame_2d.winfo_manager(), "")
        self.assertEqual(self.gui.frame_3d.winfo_manager(), "pack")

        # Retorna ao modo dividido
        self.gui._selecionar_view_tab(2)
        self.root.update_idletasks()
        self.assertEqual(len(self.gui.split_pane.panes()), 2)

    def test_top4_cards_selection_and_kpis(self):
        """Valida os 4 cards Top 4, acessibilidade de foco, KPIs e troca de seleção."""
        self.assertEqual(len(self.gui.top4_widgets), 4)
        for item in self.gui.top4_widgets:
            self.assertEqual(int(item["card"].cget("takefocus")), 1)

        self.assertEqual(
            set(self.gui.kpi_labels.keys()),
            {"code", "cl", "cd", "eff", "alpha", "lift"},
        )

        # Simula 4 candidatos e valida troca de seleção em tempo real
        self.gui.top4 = [
            ("4412", {"cl": 0.82, "cd": 0.0075, "cm": -0.09, "efficiency": 109.3, "alpha_opt": 4.0, "lift_kg": 155.0}),
            ("2412", {"cl": 0.68, "cd": 0.0068, "cm": -0.05, "efficiency": 100.0, "alpha_opt": 3.5, "lift_kg": 132.0}),
            ("2315", {"cl": 0.61, "cd": 0.0065, "cm": -0.04, "efficiency": 93.8, "alpha_opt": 3.0, "lift_kg": 121.0}),
            ("0012", {"cl": 0.50, "cd": 0.0062, "cm": 0.00, "efficiency": 80.6, "alpha_opt": 4.5, "lift_kg": 98.0}),
        ]
        self.gui._atualiza_cards_top4()
        self.gui._selecionar_asa(0)
        self.root.update_idletasks()
        self.assertEqual(self.gui.kpi_labels["code"].cget("text"), "NACA 4412")
        self.assertEqual(self.gui.top4_widgets[0]["tag"].cget("text"), "SELECIONADA")

        self.gui._selecionar_asa(2)
        self.root.update_idletasks()
        self.assertEqual(self.gui.kpi_labels["code"].cget("text"), "NACA 2315")
        self.assertEqual(self.gui.top4_widgets[2]["tag"].cget("text"), "SELECIONADA")
        self.assertEqual(self.gui.top4_widgets[0]["tag"].cget("text"), "")

    def test_keyboard_shortcuts_and_card_bindings(self):
        """Valida atalhos globais (Ctrl+Enter, Esc) e navegação por teclado nos cards Top 4."""
        self.assertTrue(self.root.bind("<Control-Return>"))
        self.assertTrue(self.root.bind("<Escape>"))

        for item in self.gui.top4_widgets:
            card = item["card"]
            self.assertTrue(card.bind("<Return>"))
            self.assertTrue(card.bind("<space>"))
            self.assertTrue(card.bind("<FocusIn>"))
            self.assertTrue(card.bind("<FocusOut>"))

        # Testa acionamento do card #1 via evento de teclado <Return>
        self.gui.top4 = [
            ("4412", {"cl": 0.82, "cd": 0.0075, "cm": -0.09, "efficiency": 109.3, "alpha_opt": 4.0, "lift_kg": 155.0}),
            ("2412", {"cl": 0.68, "cd": 0.0068, "cm": -0.05, "efficiency": 100.0, "alpha_opt": 3.5, "lift_kg": 132.0}),
        ]
        self.gui._atualiza_cards_top4()
        card1 = self.gui.top4_widgets[1]["card"]
        card1.focus_force()
        card1.event_generate("<Return>")
        self.root.update_idletasks()
        self.assertEqual(self.gui.selected_idx, 1)
        self.assertEqual(self.gui.kpi_labels["code"].cget("text"), "NACA 2412")

    def test_dark_aerospace_cad_palette_restored(self):
        """Valida que a paleta azul escura original (Dark Aerospace CAD) foi restaurada."""
        cor = self.interface.COR
        self.assertEqual(cor["bg"], "#0D1117")
        self.assertEqual(cor["surface"], "#18202C")
        self.assertEqual(cor["toolbar"], "#131922")
        self.assertEqual(cor["panel"], "#1E2836")
        self.assertEqual(cor["card_hover"], "#243142")
        self.assertEqual(cor["azul_soft"], "#172C40")
        self.assertEqual(cor["borda"], "#2A3648")
        self.assertEqual(cor["borda_forte"], "#3B4D66")
        self.assertEqual(cor["azul_primary"], "#38BDF8")
        self.assertEqual(cor["azul_hover"], "#0EA5E9")
        self.assertEqual(cor["azul_focus"], "#38BDF8")
        self.assertEqual(cor["azul_dim"], "#1D4E6B")
        self.assertEqual(cor["texto"], "#F1F5F9")
        self.assertEqual(cor["texto_sec"], "#B0BECF")
        self.assertEqual(cor["texto_dim"], "#8E9AAF")
        self.assertEqual(cor["texto_inv"], "#0D1117")

        # Fundo da janela raiz da aplicação
        self.assertEqual(self.root.cget("bg"), cor["bg"])

    def test_notebook_tabs_no_text_clipping(self):
        """Valida que as 4 abas do Notebook contêm seus rótulos completos e cabem sem corte."""
        import tkinter.font as tkfont

        expected_titles = [
            "1. Voo & Carga",
            "2. Geometria 3D",
            "3. Seções Alares",
            "4. XFOIL & Busca",
        ]
        tabs = self.gui.nb_config.tabs()
        self.assertEqual(len(tabs), 4)

        actual_titles = [self.gui.nb_config.tab(t, "text").strip() for t in tabs]
        self.assertEqual(actual_titles, expected_titles)

        # Garante que nenhum título foi truncado ou possui reticências
        for title in actual_titles:
            self.assertFalse(title.endswith("..."))
            self.assertNotIn("...", title)
            self.assertGreater(len(title), 5)

        # Medição de largura dos textos para assegurar que cabem na barra de abas
        f = tkfont.Font(font=self.interface.FONTE["sec"])
        total_text_width = sum(f.measure(t) for t in actual_titles)
        # Cada aba tem padding horizontal de 10px em cada lado (20px total)
        total_tabs_width = total_text_width + (len(actual_titles) * 20)
        nb_width = self.gui.nb_config.winfo_width()
        panel_width = self.gui.panel_left.winfo_width()

        self.assertLess(total_tabs_width, nb_width, f"Largura das abas ({total_tabs_width}px) excede nb_config ({nb_width}px)")
        self.assertLess(total_tabs_width, panel_width, f"Largura das abas ({total_tabs_width}px) excede panel_left ({panel_width}px)")

    def test_notebook_tab_style_constant_size_on_tab_switch(self):
        """Valida que o estilo OpenRocket.TNotebook.Tab mantém tamanho constante (expand/padding) ao alternar abas 0..3."""
        from tkinter import ttk

        s = ttk.Style()

        def _to_ints(val):
            if isinstance(val, (tuple, list)):
                return tuple(int(str(x)) for x in val)
            return tuple(int(x) for x in str(val).split())

        # Validação do mapeamento estático de expand e padding
        exp_selected = _to_ints(s.lookup("OpenRocket.TNotebook.Tab", "expand", ["selected"]))
        exp_unselected = _to_ints(s.lookup("OpenRocket.TNotebook.Tab", "expand", ["!selected"]))
        self.assertEqual(exp_selected, (0, 0, 0, 0))
        self.assertEqual(exp_unselected, (0, 0, 0, 0))

        pad_selected = _to_ints(s.lookup("OpenRocket.TNotebook.Tab", "padding", ["selected"]))
        pad_active = _to_ints(s.lookup("OpenRocket.TNotebook.Tab", "padding", ["active"]))
        pad_unselected = _to_ints(s.lookup("OpenRocket.TNotebook.Tab", "padding", ["!selected"]))
        self.assertEqual(pad_selected, (10, 6))
        self.assertEqual(pad_active, (10, 6))
        self.assertEqual(pad_unselected, (10, 6))

        expected_titles = [
            "1. Voo & Carga",
            "2. Geometria 3D",
            "3. Seções Alares",
            "4. XFOIL & Busca",
        ]

        # Alterna sequencialmente entre as abas 0..3 e valida integridade e constância de tamanho
        for idx in range(4):
            self.gui.nb_config.select(idx)
            self.root.update_idletasks()
            self.assertEqual(self.gui.nb_config.index(self.gui.nb_config.select()), idx)

            # Garante que nenhuma aba sofreu corte/alteração de texto durante a troca
            current_titles = [self.gui.nb_config.tab(i, "text").strip() for i in range(4)]
            self.assertEqual(current_titles, expected_titles)

            # Verifica que o estado de expand e padding do estilo permanece uniforme
            self.assertEqual(
                _to_ints(s.lookup("OpenRocket.TNotebook.Tab", "expand", ["selected"])),
                _to_ints(s.lookup("OpenRocket.TNotebook.Tab", "expand", ["!selected"])),
            )
            self.assertEqual(
                _to_ints(s.lookup("OpenRocket.TNotebook.Tab", "padding", ["selected"])),
                _to_ints(s.lookup("OpenRocket.TNotebook.Tab", "padding", ["!selected"])),
            )

    def test_gui_bidirectional_planform_sync_without_loops(self):
        """Valida sincronização bidirecional entre envergadura, cordas, afilamento e alongamento na GUI sem loops de evento."""
        # Valores iniciais recomendados
        self.assertEqual(self.gui.vars_3d["taper_ratio"].get(), "0.583")
        self.assertEqual(self.gui.vars_3d["aspect_ratio"].get(), "5.26")
        self.assertFalse(self.gui._syncing_planform)

        # 1. Edição de taper_ratio -> sincroniza tip_chord_mm e aspect_ratio
        self.gui.vars_3d["taper_ratio"].set("0.500")
        self.root.update_idletasks()
        self.assertEqual(self.gui.vars_3d["tip_chord_mm"].get(), "600.0")
        self.assertEqual(self.gui.vars_3d["aspect_ratio"].get(), "5.56")
        self.assertFalse(self.gui._syncing_planform)

        # 2. Edição de aspect_ratio -> sincroniza span_mm mantendo cordas
        self.gui.vars_3d["aspect_ratio"].set("6.00")
        self.root.update_idletasks()
        self.assertEqual(self.gui.vars_3d["span_mm"].get(), "5400.0")
        self.assertEqual(self.gui.vars_3d["tip_chord_mm"].get(), "600.0")
        self.assertFalse(self.gui._syncing_planform)

        # 3. Edição de span_mm -> sincroniza aspect_ratio
        self.gui.vars_3d["span_mm"].set("7200.0")
        self.root.update_idletasks()
        self.assertEqual(self.gui.vars_3d["aspect_ratio"].get(), "8.00")
        self.assertFalse(self.gui._syncing_planform)

        # 4. Edição de root_chord_mm -> sincroniza taper_ratio e aspect_ratio
        self.gui.vars_3d["root_chord_mm"].set("1000.0")
        self.root.update_idletasks()
        self.assertEqual(self.gui.vars_3d["taper_ratio"].get(), "0.600")
        self.assertEqual(self.gui.vars_3d["aspect_ratio"].get(), "9.00")
        self.assertFalse(self.gui._syncing_planform)

        # 5. Edição de tip_chord_mm -> sincroniza taper_ratio e aspect_ratio
        self.gui.vars_3d["tip_chord_mm"].set("500.0")
        self.root.update_idletasks()
        self.assertEqual(self.gui.vars_3d["taper_ratio"].get(), "0.500")
        self.assertEqual(self.gui.vars_3d["aspect_ratio"].get(), "9.60")
        self.assertFalse(self.gui._syncing_planform)

        # 6. Tolerância a entradas malformadas/não-numéricas sem travar ou entrar em loop infinito
        self.gui.vars_3d["taper_ratio"].set("texto_invalido")
        self.root.update_idletasks()
        self.assertFalse(self.gui._syncing_planform)


    def test_run_3d_generator_error_logging(self):
        """Valida geração de log detalhado (picogk_error.log) e mensagem rica quando Módulo 2 falha."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            dat_invalido = tmp_dir / "inexistente.dat"
            stl_out = tmp_dir / "saida.stl"
            params = pipeline.Wing3DParams()

            # Caso 1: Arquivo .dat inexistente
            ok, _, msg = pipeline.run_3d_generator(dat_invalido, stl_out, params)
            self.assertFalse(ok)
            self.assertTrue((tmp_dir / "picogk_error.log").exists())
            self.assertIn("Arquivo .dat não encontrado", msg)

            # Caso 2: Execução com erro retornando código não-zero
            dat_valido = tmp_dir / "perfil.dat"
            dat_valido.write_text("0.0 0.0\n1.0 0.0\n", encoding="utf-8")
            from unittest.mock import patch, MagicMock

            mock_proc = MagicMock()
            mock_proc.returncode = 1
            mock_proc.stdout = ["error CS0246: O nome do tipo ou do namespace 'Leap71' não pode ser encontrado", "Falha no build"]

            with patch("subprocess.Popen", return_value=mock_proc):
                logs_recebidos = []
                ok2, _, msg2 = pipeline.run_3d_generator(
                    dat_valido, stl_out, params, log_callback=logs_recebidos.append
                )
                self.assertFalse(ok2)
                self.assertIn("código 1", msg2)
                self.assertIn("CS0246", msg2)
                self.assertTrue((tmp_dir / "picogk_error.log").exists())
                self.assertTrue((tmp_dir / "picogk_run.log").exists())
                log_conteudo = (tmp_dir / "picogk_error.log").read_text(encoding="utf-8")
                self.assertIn("CS0246", log_conteudo)


if __name__ == "__main__":
    unittest.main()
