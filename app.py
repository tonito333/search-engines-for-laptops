from typing import Optional, Dict, Any
from flask import Flask, request, jsonify, render_template
from search_engine import search_laptops

app = Flask(__name__, template_folder="templates")


@app.route("/")
def index() -> str:
    """
    Render the main page with default price range.
    """
    price_range: Dict[str, int] = {"min": 100, "max": 5000}
    return render_template("index.html", price_range=price_range)


@app.route("/search_api")
def search_api() -> Any:
    """
    API endpoint to search for laptops based on query parameters.
    """
    query: str = request.args.get("query", "")
    min_price: Optional[float] = request.args.get("min_price", type=float)
    max_price: Optional[float] = request.args.get("max_price", type=float)
    sort: str = request.args.get("sort", "")
    page: int = request.args.get("page", 1, type=int)
    source: Optional[str] = request.args.get("source")
    model: Optional[str] = request.args.get("model")

    data = search_laptops(
        query=query,
        min_price=min_price,
        max_price=max_price,
        sort=sort,
        page=page,
        per_page=24,
        source=source,
        model=model
    )

    return jsonify(data)


if __name__ == "__main__":
    app.run(debug=True)
