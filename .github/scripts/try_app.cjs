// Loads the published app archive into Pyodide, imports every page and generates a recipe.
// A compiled module that the browser could not run stops the deploy here.
//
//   node try_app.cjs <folder with node_modules/pyodide> <app.zip>
const fs = require("fs");
const path = require("path");

const [, , modules, archive] = process.argv;
const { loadPyodide } = require(path.resolve(modules, "node_modules/pyodide"));

(async () => {
  const python = await loadPyodide();
  python.registerJsModule("flet_js", { documentUrl: "http://localhost/" });
  python.unpackArchive(new Uint8Array(fs.readFileSync(archive)), "zip");
  const result = await python.runPythonAsync(`
import importlib, sys
sys.path += [".", "__pypackages__"]
for name in ("account", "about", "home", "recipes", "statistics"):
    importlib.import_module(f"frontend.src.views.{name}_view")
importlib.import_module("frontend.src.add_product_table.table_ui.product_table_ui")
from backend.recipe_generator import RecipeGenerator
recipe = RecipeGenerator.generate_recipe({"Sugar": 0.5, "Palm oil": None, "Hazelnuts": 0.13, "Cocoa": None})
total = sum(item["mean"] for item in recipe.values())
assert list(recipe) == ["Sugar", "Palm oil", "Hazelnuts", "Cocoa"] and abs(total - 100) < 0.1, recipe
str(recipe)
`);
  console.log("The app runs in Pyodide", python.version, result);
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
