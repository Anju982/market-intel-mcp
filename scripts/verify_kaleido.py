import os
import sys

import plotly.graph_objects as go


def verify_kaleido():
    print("Verifying Kaleido installation...")
    try:
        import kaleido

        version = getattr(kaleido, "__version__", "unknown")
        print(f"Kaleido version: {version}")
    except ImportError:
        print("Error: Kaleido not installed.")
        sys.exit(1)

    try:
        import plotly

        print(f"Plotly version: {plotly.__version__}")
    except ImportError:
        print("Error: Plotly not installed.")
        sys.exit(1)

    print("Attempting to generate a test chart and save as PNG...")
    fig = go.Figure(data=[go.Scatter(y=[1, 3, 2], name="Test")])
    fig.update_layout(title="Kaleido Verification Chart")

    test_file = "test_kaleido_output.png"
    try:
        fig.write_image(test_file)
        if os.path.exists(test_file):
            print(f"SUCCESS: Chart saved to {test_file}")
            os.remove(test_file)
        else:
            print("ERROR: write_image completed but file not found.")
            sys.exit(1)
    except Exception as e:
        print(f"FAILURE: Could not generate chart image. Error: {e}")
        print("\nPossible solutions:")
        print("1. Run: pip install -U kaleido  (see requirements.txt for the minimum version)")
        print("2. Run: plotly_get_chrome")
        print(
            "3. Ensure system libraries are installed: sudo apt-get install -y libnss3 libatk-bridge2.0-0 libcups2 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libgbm1 libasound2 libpangocairo-1.0-0 libxshmfence1 libx11-xcb1 xvfb"
        )
        sys.exit(1)


if __name__ == "__main__":
    verify_kaleido()
