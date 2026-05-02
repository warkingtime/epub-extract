# 📚 EPUB Extract

A high-fidelity utility for extracting structured content from EPUB files into Markdown, Plain Text, or portable Standalone HTML.

---

## ✨ Features

- **🎯 Markdown (md)**: Powered by Microsoft's `markitdown` for clean, semantically correct Markdown.
- **📑 Plain Text (txt)**: Reliable structural extraction from the internal XHTML spine.
- **🌐 Standalone HTML (html)**: Combines all chapters into a single, portable file with images embedded as **Base64 Data URIs**.
- **🔗 Link Conservation**: Automatically fixes internal cross-references to ensure they work in the single-file output.
- **🧹 Intelligent Cleanup**: Automatically strips boilerplate scripts, styles, and unnecessary tags.

---

## 🚀 Installation

The recommended way to install is via [uv](https://github.com/astral-sh/uv):

```bash
# Install as a global tool
uv tool install .

# Or just sync for local development
uv sync
```

---

## 🛠 Usage

Once installed, you can use the `epub-extract` command directly.

### 📖 Basic Extraction
Extract the content of an EPUB to Markdown. By default, it creates a file named `<basename>.md` in the same directory as the input:
```bash
epub-extract path/to/book.epub
```

### 💾 Custom Output Path
```bash
epub-extract path/to/book.epub -o custom/path/output.md
```

### 🖥 Output to stdout
If you prefer to pipe the output or see it in the terminal:
```bash
epub-extract path/to/book.epub --stdout
```

### 🎨 Format Selection
Choose between `md`, `txt`, or `html` formats. The default output filename will automatically use the correct extension:
```bash
epub-extract path/to/book.epub --format html
epub-extract path/to/book.epub --format txt
```

---

## 🏗 Internal Architecture

EPUB files are complex ZIP archives. This tool automates the process of:
1. **Parsing the Spine**: Navigating the `.opf` manifest and reading documents in the correct order.
2. **Media Processing**: Mapping internal image assets and converting them to embedded Data URIs.
3. **Cross-Reference Mapping**: Building an internal ID map to preserve navigation links across combined documents.
4. **Post-Processing**: Using regex and BeautifulSoup to sanitize and format the final output.
