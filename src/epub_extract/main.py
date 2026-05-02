import base64
import mimetypes
import re
from enum import Enum
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from typing_extensions import Annotated

try:
    from markitdown import MarkItDown

    HAS_MARKITDOWN = True
except ImportError:
    HAS_MARKITDOWN = False

try:
    import ebooklib  # type: ignore
    from bs4 import BeautifulSoup
    from ebooklib import epub  # type: ignore

    HAS_EBOOKLIB = True
except ImportError:
    HAS_EBOOKLIB = False

# Initialize console for rich output
console = Console(stderr=True)
stdout_console = Console()


class OutputFormat(str, Enum):
    md = "md"
    txt = "txt"
    html = "html"


app = typer.Typer(
    help="Extract text and content from EPUB files with multiple format options.",
    add_completion=False,
    rich_markup_mode="rich",
)


def extract_with_markitdown(epub_path: Path) -> str:
    """Extract text using MarkItDown (converts to Markdown)."""
    if not HAS_MARKITDOWN:
        raise ImportError(
            "markitdown is not installed. Run 'uv sync' to install dependencies."
        )

    md = MarkItDown()
    result = md.convert(str(epub_path))
    return result.text_content


def extract_with_ebooklib(epub_path: Path) -> str:
    """Extract text using EbookLib and BeautifulSoup (raw text)."""
    if not HAS_EBOOKLIB:
        raise ImportError(
            "ebooklib or beautifulsoup4 is not installed. Run 'uv sync' to install dependencies."
        )

    book = epub.read_epub(str(epub_path))
    chapters = []

    for item in book.get_items_of_type(ebooklib.ITEM_DOCUMENT):
        soup = BeautifulSoup(item.get_content(), "xml")
        # Remove script and style elements
        for script_or_style in soup(["script", "style"]):
            script_or_style.decompose()

        # Get text, clean up whitespace
        text = soup.get_text()
        lines = (line.strip() for line in text.splitlines())
        chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
        text = "\n".join(chunk for chunk in chunks if chunk)

        if text:
            chapters.append(text)

    return "\n\n--- CHAPTER BREAK ---\n\n".join(chapters)


def extract_as_html(epub_path: Path) -> str:
    """Extract and combine XHTML documents into a single standalone HTML file."""
    if not HAS_EBOOKLIB:
        raise ImportError(
            "ebooklib or beautifulsoup4 is not installed. Run 'uv sync' to install dependencies."
        )

    book = epub.read_epub(str(epub_path))

    # 1. Map images to Data URIs
    image_map = {}
    for item in book.get_items_of_type(ebooklib.ITEM_IMAGE):
        name = item.get_name()
        basename = name.split("/")[-1]
        mime_type, _ = mimetypes.guess_type(name)
        if not mime_type:
            mime_type = "image/jpeg"
        b64_data = base64.b64encode(item.get_content()).decode()
        image_map[name] = f"data:{mime_type};base64,{b64_data}"
        image_map[basename] = image_map[name]

    # 2. Process documents
    full_html = [
        "<!DOCTYPE html>",
        "<html>",
        "<head>",
        '<meta charset="utf-8">',
        "<style>",
        "body { max-width: 800px; margin: 40px auto; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; line-height: 1.6; padding: 0 20px; color: #333; }",
        "img { max-width: 100%; height: auto; display: block; margin: 20px auto; }",
        "a { color: #0066cc; text-decoration: none; }",
        "a:hover { text-decoration: underline; }",
        "hr { border: 0; border-top: 1px solid #eee; margin: 40px 0; }",
        "</style>",
        "</head>",
        "<body>",
    ]

    for item in book.get_items_of_type(ebooklib.ITEM_DOCUMENT):
        name = item.get_name()
        basename = name.split("/")[-1]
        try:
            content = item.get_content().decode("utf-8")
        except UnicodeDecodeError:
            content = item.get_content().decode("latin-1")

        soup = BeautifulSoup(content, "xml")
        body = soup.find("body")
        if not body:
            continue

        # Prefix all IDs to prevent collisions and match our link format
        for tag in body.find_all(id=True):
            tag["id"] = f"{basename}#{tag['id']}"

        # Add anchor for the file start
        file_anchor = soup.new_tag("div", id=basename)
        body.insert(0, file_anchor)

        # Fix image src
        for img in body.find_all("img"):
            src_val = img.get("src")
            if not src_val or not isinstance(src_val, str):
                continue

            img_basename = src_val.split("/")[-1]
            if src_val in image_map:
                img["src"] = image_map[src_val]
            elif img_basename in image_map:
                img["src"] = image_map[img_basename]

        # Fix internal links
        for a in body.find_all("a", href=True):
            href_val = a.get("href")
            if not href_val or not isinstance(href_val, str):
                continue

            if href_val.startswith("#"):
                # Internal fragment: #id -> #basename#id
                a["href"] = f"#{basename}{href_val}"
            elif ".xhtml" in href_val:
                # Link to another file: other.xhtml#id -> #other.xhtml#id
                # or other.xhtml -> #other.xhtml
                a["href"] = f"#{href_val}"

        # Extract contents of body
        inner_content = "".join(str(c) for c in body.contents)
        full_html.append(f'<section class="epub-file" id="section-{basename}">')
        full_html.append(inner_content)
        full_html.append("</section>")
        full_html.append("<hr/>")

    full_html.append("</body></html>")
    return "\n".join(full_html)


def get_epub_mapping(epub_path: Path):
    """Map EPUB internal files and IDs to their text titles/headers."""
    if not HAS_EBOOKLIB:
        return {}

    mapping = {}
    book = epub.read_epub(str(epub_path))
    for item in book.get_items_of_type(ebooklib.ITEM_DOCUMENT):
        name = item.get_name()
        basename = name.split("/")[-1]
        soup = BeautifulSoup(item.get_content(), "xml")

        # Map filename itself to the first H1 text
        h1 = soup.find("h1")
        if h1:
            mapping[basename] = h1.get_text(strip=True)

        # Map all IDs to their text content or nearby header text
        for tag in soup.find_all(id=True):
            id_val = tag["id"]
            text = tag.get_text(strip=True)
            if not text or len(text) < 3:
                # Try to find a header nearby
                header = tag.find_parent(re.compile("^h[1-6]$"))
                if not header:
                    header = tag.find(re.compile("^h[1-6]$"))
                if header:
                    text = header.get_text(strip=True)

            if text and len(text) >= 3:
                mapping[f"{basename}#{id_val}"] = text
    return mapping


def conserve_internal_links(md_text: str, mapping: dict) -> str:
    """Post-process markdown to add anchors and update internal links."""
    # Sort by text length descending to avoid partial matches
    sorted_items = sorted(mapping.items(), key=lambda x: len(x[1]), reverse=True)
    processed_targets = set()

    for link_target, text in sorted_items:
        if not text or link_target in processed_targets:
            continue

        escaped_text = re.escape(text)
        pattern = re.compile(
            rf"^(#+)\s+({escaped_text})\s*$", re.MULTILINE | re.IGNORECASE
        )

        def add_anchor(match):
            return f'<a id="{link_target}"></a>\n{match.group(1)} {match.group(2)}'

        new_md_text = pattern.sub(add_anchor, md_text)
        if new_md_text != md_text:
            md_text = new_md_text
            processed_targets.add(link_target)

    # Convert links: [text](file.xhtml#id) -> [text](#file.xhtml#id)
    md_text = re.sub(
        r"\[([^\]]+)\]\(([^)]+?\.xhtml(?:#[^)]+)?)\)", r"[\1](#\2)", md_text
    )
    return md_text


@app.command()
def extract(
    input_path: Annotated[
        Path, typer.Argument(help="Path to the EPUB file", exists=True, dir_okay=False)
    ],
    output: Annotated[
        Optional[Path],
        typer.Option("--output", "-o", help="Output file path"),
    ] = None,
    format: Annotated[
        OutputFormat, typer.Option("--format", "-f", help="Output format (default: md)")
    ] = OutputFormat.md,
    stdout: Annotated[
        bool, typer.Option("--stdout", help="Output to stdout instead of a file")
    ] = False,
):
    """
    Extract text and content from EPUB files into Markdown, Plain Text, or Standalone HTML.
    """
    try:
        if format == OutputFormat.md:
            console.print(f"[bold blue]Extracting[/] '{input_path}' as Markdown...")
            text = extract_with_markitdown(input_path)
            console.print("[bold blue]Conserving[/] internal links...")
            mapping = get_epub_mapping(input_path)
            text = conserve_internal_links(text, mapping)
        elif format == OutputFormat.html:
            console.print(
                f"[bold blue]Extracting[/] '{input_path}' as Standalone HTML..."
            )
            text = extract_as_html(input_path)
        else:
            console.print(f"[bold blue]Extracting[/] '{input_path}' as Plain Text...")
            text = extract_with_ebooklib(input_path)

        if stdout:
            stdout_console.print(text)
        else:
            if not output:
                # Default: <basename>.<format> in the same place
                output = input_path.with_suffix(f".{format.value}")

            output.write_text(text, encoding="utf-8")
            console.print(f"[bold green]Success![/] Extracted to '{output}'")

    except Exception as e:
        console.print(f"[bold red]Error:[/] {e}")
        raise typer.Exit(code=1)


def main():
    app()


if __name__ == "__main__":
    main()
