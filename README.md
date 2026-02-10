# 🤖 AI-Powered Web Auto-Filler & Scraper (Prototype)

An intelligent browser automation tool designed to analyze web pages for LLM-based processing. It captures full-page context through smart scrolling and stitching, extracting interactable DOM elements for AI agents to understand and manipulate.

## ✨ Key Features

- **Smart Page Analysis**: Automatically detects scrollable areas and captures full-page screenshots by stitching viewport segments.
- **DOM Logic Injection**: Injects custom JavaScript (`domUtils.js`, `boundingBox.js`) to identify and label interactable elements (buttons, inputs, etc.).
- **Visual Grounding**: Draws bounding boxes around elements and maps them to JSON logs, enabling multimodal LLMs to "see" the page structure.
- **Stealth Mode**: Integrates `playwright-stealth` to bypass basic bot detection mechanisms.
- **Modular Architecture**: Clean separation of concerns (Core Logic, Browser Control, DOM Handling) for maintainability and scalability.

## 🛠️ Tech Stack

- **Python 3.10+**
- **Playwright** (Browser Automation)
- **Pillow (PIL)** (Image Processing & Stitching)
- **PyYAML** (Configuration Management)

## 📂 Project Structure

```
autofiller_llm/
├── config.yaml              # Centralized configuration (Browser, Scraper, Agent settings)
├── imag.py                  # Main entry point & orchestrator
├── core/
│   ├── browser_handler.py   # Playwright lifecycle & stealth management
│   ├── dom_handler.py       # DOM injection & element discovery logic
│   └── image_processor.py   # Smart screenshot stitching algorithms
├── js/
│   ├── domUtils.js          # Client-side DOM traversal & analysis
│   └── boundingBox.js       # Visual overlay rendering
└── utils/
    └── config_loader.py     # Robust config loading with defaults
```

## 🚀 Getting Started

### Prerequisites

- Python 3.10 or higher
- [Miniconda](https://docs.conda.io/en/latest/miniconda.html) (recommended)

### Installation

1. **Clone the repository**
   ```bash
   git clone https://github.com/yourusername/autofiller-llm.git
   cd autofiller_llm
   ```

2. **Install Dependencies**
   ```bash
   pip install -r requirements.txt
   playwright install
   ```

3. **Configuration**
   - Edit `config.yaml` to set your target URL and browser preferences (headless mode, viewport size).

### Usage

Run the main script:
```bash
python imag.py
```

- **Interactive Mode**:
  - `Enter`: Analyze the current page (scrolls, captures, extracts elements).
  - `t`: Switch between open browser tabs.
  - `Ctrl+C`: Exit.

## 📊 Output

Results are saved in the `output/` directory:
- `tagged_HHMMSS.png`: Annotated screenshot with bounding boxes.
- `elements_HHMMSS.json`: Detailed metadata of all interactable elements (coordinates, types, attributes).

## 📝 License

This project is licensed under the **AGPL-3.0 License**.

> **Note**: This project includes code adapted from [Skyvern](https://github.com/Skyvern-AI/skyvern) (specifically DOM analysis logic), which is licensed under AGPL-3.0.
