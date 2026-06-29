import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.orchestrator.graph import _compiled_graph  # noqa: E402

OUTPUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "graph.png")


def main() -> None:
    png_bytes = _compiled_graph.get_graph().draw_mermaid_png()
    with open(OUTPUT_PATH, "wb") as f:
        f.write(png_bytes)
    print(f"Graph saved to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
