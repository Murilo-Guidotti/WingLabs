# ✈ WingLabs Studio

**Gerador e Otimizador Aerodinâmico de Asas NACA 2D/3D** com pipeline autônoma integrada entre **XFOIL 6.99** (análise aerodinâmica 2D) e **PicoGK / LEAP71 ShapeKernel (.NET 9)** (modelagem volumétrica 3D para manufatura aditiva e CAD).

---

## Visão Geral

O **WingLabs Studio** automatiza o ciclo completo de seleção aerodinâmica e modelagem geométrica de asas baseadas em perfis **NACA de 4 dígitos**:

1. **Módulo 1 — Análise e Otimização 2D (Python + XFOIL):**
   - Calcula propriedades atmosféricas padrão **ISA** (densidade $\rho$, viscosidade dinâmica $\mu$, número de Reynolds e Mach) a partir da altitude, velocidade e corda raiz.
   - Suporta dois modos de otimização:
     - **Carga / Peso (`payload`):** calcula o $C_{L,\text{mín}}$ necessário para sustentar a massa informada na área alar trapezoidal e maximiza $C_L / C_D$.
     - **CL Alvo Fixo (`target_cl`):** busca o melhor ponto da polar dentro da tolerância $\pm \Delta C_L$.
   - Executa simulações paralelas (`ThreadPoolExecutor`) no **XFOIL** e ranqueia os **Top 4** aerofólios candidatos.
   - Exporta coordenadas e relatórios em `.dat`, `.svg`, `.json` e `.png`.

2. **Módulo 2 — Preview & Geração Volumétrica 3D (NumPy + PicoGK C#):**
   - Visualização **3D em tempo real** da asa na interface gráfica com resolução e sincronização geométrica completa: envergadura, corda raiz, corda ponta, **alongamento (AR)**, **afilamento ($\lambda = c_t/c_r$)**, enflechamento, torção geométrica na ponta e diedro usando malha vetorizada em NumPy.
   - Integração autônoma via JSON (`wing3d_config.json`) com o projeto C# (`3D Generator/winglabs.csproj`) para geração de malha sólida **`.stl`** baseada em *voxels* via **PicoGK**, com suporte a flags de linha de comando (`--aspect-ratio`/`--ar` e `--taper-ratio`/`--tr`).

---

## Estrutura do Projeto

```text
WingLabs/
├── main.py                      # Ponto de entrada unificado (GUI por padrão ou --cli)
├── pyproject.toml               # Metadados do projeto e configuração de lint
├── requirements.txt             # Dependências Python fixadas
├── xfoil.exe                    # Executável do solver aerodinâmico XFOIL
├── README.md                    # Documentação principal
├── LICENSE                      # Licença do projeto
│
├── winglabs/                    # Pacote principal Python
│   ├── __init__.py
│   ├── __main__.py              # Permite execução via `python -m winglabs`
│   ├── paths.py                 # Resolução centralizada de caminhos (dev e PyInstaller)
│   ├── cli.py                   # Interface de linha de comando (CLI)
│   ├── core/
│   │   ├── environment.py       # Atmosfera padrão ISA, área alar e CL requerido
│   │   ├── naca.py              # Gerador matemático de perfis NACA 4 dígitos
│   │   └── pipeline.py          # Orquestração do Módulo 2 (PicoGK) e malha 3D preview
│   ├── aero/
│   │   ├── xfoil_engine.py      # Wrapper XFOIL, parser de polares e exportadores 2D
│   │   ├── script_sender.py     # Gerador de scripts de comando para o XFOIL
│   │   ├── naca_tester.py       # Execução unitária e filtros físicos por Reynolds
│   │   └── optimizer.py         # Busca paralela Multi-Thread e ranking Top 4
│   └── ui/
│       └── app.py               # Interface desktop Tkinter (Dark Aerospace CAD)
│
├── tests/
│   └── test_winglabs.py         # Suíte de testes unitários e de layout/fluxo da UI
│
├── 3D Generator/                # Módulo 2 em C# (.NET 9 + PicoGK + LEAP71 ShapeKernel)
│   ├── Program.cs
│   ├── winglabs.csproj
│   ├── src/
│   └── LEAP71_ShapeKernel/
│
├── XFOIL6.99/                   # Distribuição de referência do XFOIL 6.99
└── output/                      # Diretório padrão para arquivos exportados (.dat, .svg, .json, .stl)
```

## Interface Gráfica Estilo OpenRocket

A interface desktop do **WingLabs Studio** foi desenvolvida em **Tkinter / ttk**, inspirada nas diretrizes de usabilidade de softwares aeroespaciais como o **OpenRocket** e concebida com foco em acessibilidade e rigor técnico.

### Organização da Interface

1. **Menu Superior & Barra de Ferramentas (Toolbar):**
   - **Menu Superior:** Menus suspensos estruturados (*Arquivo*, *Editar*, *Exibir*, *Ajuda*) com atalhos de teclado mapeados, opções de exportação direta (.SVG, .DAT, .JSON ou pacote completo) e alternância de modos de exibição.
   - **Barra de Ferramentas (Toolbar):** Acesso rápido aos comandos principais (*▶ Executar Otimização*, *↺ Padrões*, *⚙ Gerar STL 3D*), toggle de pipeline automática e indicador de estado/badge em tempo real (`PRONTO`, `PROCESSANDO`, etc.).

2. **Divisória Redimensionável (PanedWindow):**
   - Divisão horizontal ergonômica com proporção balanceada entre configuração e visualização, ajustável pelo usuário.
   - **Painel Esquerdo (Notebook de 4 Abas OpenRocket):**
     - **1. Voo & Carga:** Alternância entre critérios de dimensionamento (Carga/Massa paga ou CL alvo fixo), definição de altitude de voo e velocidade de cruzeiro, além de diagnóstico atmosférico ISA em tempo real (Reynolds, Mach, densidade $\rho$, área alar $S$ e $C_L$ requerido).
     - **2. Geometria 3D:** Parâmetros do plano de forma com sincronização bidirecional em tempo real (envergadura, cordas raiz/ponta, **afilamento $\lambda = c_t/c_r$** [faixa 0.05 a 2.00] e **alongamento (AR)** [faixa 0.50 a 50.00], enflechamento, torção geométrica e diedro) e parâmetros de refinamento para o gerador volumétrico PicoGK (resolução de voxel, espessura de casca, transições elípticas e curvatura de ponta).
     - **3. Seções Alares:** Navegação interativa e inspeção por estações/seções ao longo da envergadura (posição Z, corda local, deslocamento de enflechamento, elevação de diedro, torção local e fator de espessura relativa), com inserção e remoção de seções.
     - **4. XFOIL & Busca:** Configuração fina do resolvedor XFOIL (tolerância de $C_L$, limite de curvatura/camber, varredura de ângulo de ataque $\alpha$, número de painéis, iterações viscosas, threads da CPU, lista de espessuras relativas e filtros de $C_D$ e eficiência teórica).

3. **Área Principal de Visualização (Painel Direito):**
   - **Top 4 Cards de Candidatos:** Cartões interativos focáveis que exibem o ranking dos 4 melhores perfis NACA encontrados, com seus respectivos $C_L/C_D$, $C_L$, $C_D$ e $\alpha$. A seleção de qualquer card atualiza instantaneamente a visualização gráfica e os dados do modelo.
   - **Alternância de Modos de Visualização:**
     - *Visão Dividida (Split):* Exibição lado a lado do perfil 2D e do modelo 3D.
     - *Apenas Perfil 2D:* Gráfico detalhado com contorno do aerofólio e distribuição de pressão/polares XFOIL.
     - *Apenas Modelo 3D:* Renderização isométrica/3D interativa da asa completa com controle de rotação e visualização de torção/diedro.
   - **Barra de KPIs da Asa Ativa:** Painel inferior com métricas-chave consolidadas (Aerofólio Ativo, $C_L$ de Sustentação, $C_D$ de Arrasto, Eficiência $C_L/C_D$, Ângulo Ótimo $\alpha$ e Capacidade de Sustentação).
   - **Barra de Exportação:** Botões dedicados para exportar perfis em `.svg`, coordenadas em `.dat`, metadados em `.json`, pacote completo e despacho direto para geração volumétrica `.stl` via PicoGK.
   - **Barra de Status Inferior:** Mensagens de contexto operacional, log dinâmico de execução e barra de progresso visual de convergência.

### Acessibilidade WCAG 2.1 AA

A interface foi projetada em conformidade com as diretrizes internacionais de acessibilidade **WCAG 2.1 nível AA**:
- **Contraste de Cores:** Relação de contraste rigorosamente $\ge 4.5:1$ para textos normais e $\ge 3.0:1$ para textos grandes/elementos gráficos de interface com a paleta **Dark Aerospace CAD** (texto principal claro `#F1F5F9`, secundário `#B0BECF` e atenuado `#8E9AAF` sobre fundo `#0D1117`, painel `#1E2836` e superfícies `#18202C`, com destaque primário `#38BDF8`).
- **Navegação Completa por Teclado:** Foco visual nítido (`highlightthickness=2`, anel de foco `azul_focus` `#38BDF8`) em cards, campos e botões. Suporte a navegação por <kbd>Tab</kbd> / <kbd>Shift+Tab</kbd> e ativação com <kbd>Enter</kbd> / <kbd>Espaço</kbd>.
- **Seletor de Abas Estável:** Estilo de abas do Notebook configurado para manter dimensões constantes sem deslocamento ou clipping visual na troca de abas.
- **Atalhos Globais:**
  - <kbd>Ctrl + Enter</kbd>: Inicia a otimização aerodinâmica 2D.
  - <kbd>Esc</kbd>: Cancela a otimização em andamento com interrupção segura de threads.
  - <kbd>Tab</kbd> + <kbd>Enter</kbd> / <kbd>Espaço</kbd>: Seleção e ativação rápida dos cards Top 4.

---

## Pré-requisitos

- **Sistema Operacional:** Windows 10/11 (necessário para `xfoil.exe` e renderização DPI-aware).
- **Python:** 3.11 ou superior.
- **XFOIL:** `xfoil.exe` presente na raiz do repositório (`WingLabs/xfoil.exe`).
- **.NET SDK 9.0** *(opcional para uso 2D, obrigatório para geração `.stl` via Módulo 2 PicoGK)*.

---

## Instalação

```powershell
# 1. Crie e ative o ambiente virtual
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Instale as dependências Python
pip install -r requirements.txt
```

---

## Como Executar

### Interface Gráfica (Padrão)

```powershell
python main.py
```

Ou diretamente como módulo Python:

```powershell
python -m winglabs
```

**Atalhos na GUI:**
- `Ctrl + Enter`: inicia a otimização aerodinâmica 2D.
- `Esc`: cancela a otimização em andamento.
- `Tab + Enter` / clique nos cards **Top 4**: alterna em tempo real entre os 4 melhores perfis nos gráficos 2D e 3D.

### Modo Terminal (CLI)

```powershell
python main.py --cli
```

Na CLI interativa, o usuário define os parâmetros operacionais e do plano de forma alar, com exibição instantânea da área alar calculada ($S$), **Alongamento ($AR$)** e **Afilamento ($\lambda$)**.

### Gerador Volumétrico 3D (Módulo 2 C# / PicoGK)

O executável C# do gerador volumétrico (`3D Generator/winglabs.csproj`) lê as configurações através de `wing3d_config.json` ou sobrescreve parâmetros via argumentos de linha de comando:

```powershell
dotnet run --project "3D Generator/winglabs.csproj" -- --dat output/naca_2412.dat --stl output/wing_2412.stl --span 5000 --root-chord 1200 --tip-chord 700 --ar 5.26 --tr 0.583
```

**Parâmetros de Plano de Forma do Gerador 3D (Flags CLI & JSON):**
- `--aspect-ratio <val>` ou `--ar <val>`: Alongamento ($AR = b^2/S$), faixa suportada `[0.50, 50.00]`.
- `--taper-ratio <val>` ou `--tr <val>`: Razão de afilamento ($\lambda = c_t/c_r$), faixa suportada `[0.05, 2.00]`.
- `--span <mm>`: Envergadura total da asa.
- `--root-chord <mm>` / `--tip-chord <mm>`: Corda na raiz e corda na ponta.
- `--twist <deg>`, `--sweep <deg>`, `--dihedral <deg>`: Torção geométrica, enflechamento e diedro.
- Configuração persistida e transmitida via `wing3d_config.json` contendo `aspect_ratio` e `taper_ratio` sincronizados.

---

## Testes Automatizados

A suíte em `tests/test_winglabs.py` valida a geração matemática NACA, cálculos atmosféricos ISA, seleção de polares, filtros físicos, exportadores, malha 3D vetorizada e integridade geométrica da interface:

```powershell
python -m unittest discover -s tests -v
```

---

## Licença

Consulte o arquivo [LICENSE](LICENSE) para detalhes sobre termos de uso e distribuição.
