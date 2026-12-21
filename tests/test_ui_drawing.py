"""Home Drawing: device default, live layer selection and stable settings rows."""
import json
import re
import unittest
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "launcher-ui"
APP = UI / "app"
SRC = APP / "src/io/cleanyourtv/ui"


def read(name):
    return (SRC / name).read_text(encoding="utf-8")


class DrawingSource(unittest.TestCase):
    def test_auto_keeps_device_rule_and_smooth_only_overrides_ram(self):
        prefs = read("Prefs.java")
        self.assertIn('DRAWINGS = {"auto", "smooth", "light"}', prefs)
        self.assertIn('sp().getString("drawing", "auto")', prefs)
        self.assertIn('return validDrawing(v) ? v : "auto";', prefs)
        ui = read("Ui.java")
        self.assertIn('static volatile boolean LEGACY;', ui)
        # SDK < 31 always uses the light path. On 31+, "smooth" satisfies neither
        # predicate; "light" is unconditional and "auto" keeps the old RAM test.
        self.assertRegex(ui, r'LEGACY = Build\.VERSION\.SDK_INT < 31 \|\| "light"\.equals\(drawing\)\s+\|\| \("auto"\.equals\(drawing\) && smallMemory\(\)\);')
        self.assertIn('new FileReader("/proc/meminfo")', ui)
        self.assertIn('line.startsWith("MemTotal:")', ui)
        self.assertIn('< 3L * 1024 * 1024;', ui)

    def test_preference_is_applied_after_init_and_after_valid_changes(self):
        prefs = read("Prefs.java")
        init = prefs.split("static void init(Context c) {")[1].split("\n    }")[0]
        self.assertLess(init.index("app = c.getApplicationContext();"), init.index("Ui.applyDrawing();"))
        change = prefs.split("static void setDrawing(String v) {")[1].split("\n    }")[0]
        self.assertLess(change.index("if (!validDrawing(v)) return;"), change.index('put("drawing", v);'))
        self.assertLess(change.index('put("drawing", v);'), change.index("Ui.applyDrawing();"))
        reload_body = prefs.split("static void reload() {")[1].split("\n    }")[0]
        self.assertIn("Ui.applyDrawing();", reload_body)
        config = read("TvConfig.java")
        self.assertIn('if (o.has("drawing"))', config)
        self.assertIn('String drawing = o.optString("drawing");', config)
        self.assertIn('if (Prefs.validDrawing(drawing)) Prefs.setDrawing(drawing);', config)
        self.assertEqual(json.loads((UI / "config.example.json").read_text(encoding="utf-8"))["drawing"], "auto")

    def test_layers_refreshed_and_snapshots_only_used_on_light_path(self):
        home = read("HomeView.java")
        constructor = home.split("HomeView(Activity a) {")[1].split("private void applyDrawingLayers()")[0]
        resume = home.split("void resume() {")[1].split("void pause() {")[0]
        self.assertIn("applyDrawingLayers();", constructor)
        self.assertIn("applyDrawingLayers();", resume)
        layers = home.split("private void applyDrawingLayers() {")[1].split("// MARK: - Lifecycle")[0]
        self.assertIn("Ui.LEGACY ? LAYER_TYPE_NONE : LAYER_TYPE_HARDWARE", layers)
        self.assertIn("{heroLayer, status, platter, tiles, drawerLayer, sheetLayer}", layers)
        self.assertIn("v.setLayerType(type, null);", layers)
        self.assertIn("v.invalidate();", layers)
        self.assertIn("if (!Ui.LEGACY)", layers)
        for card in ("weather", "quotes"):
            self.assertIn(f"if (Ui.LEGACY) {card}Snapshot.draw(", home)
            self.assertIn(f"{card}Snapshot.clear();", layers)
        self.assertIn("else drawWeather(c, r);", home)
        self.assertIn("else drawPrices(c, r);", home)

    def test_settings_row_and_strings(self):
        settings = read("SettingsActivity.java")
        rows = {k: int(v) for k, v in re.findall(r"\b([A-Z_]+_ROWS?) = (\d+)", settings)}
        self.assertEqual(rows["DRAWING_ROW"], rows["SAVER_OK_ROW"] + 1)
        self.assertEqual(rows["WEATHER_ROW"], rows["DRAWING_ROW"] + 1)
        labels = settings.split("private String[] settingLabels() {")[1].split("return l.toArray")[0]
        adds = re.findall(r"l\.add\(([^;]*)\);", labels)
        self.assertEqual(adds.index("Strings.get(R.string.drawing)"), rows["DRAWING_ROW"])
        self.assertEqual(adds.index('"Bitcoin"'), rows["COIN_ROWS"])
        self.assertGreaterEqual(int(re.search(r"new Spring\[(\d+)\]", settings)[1]), len(adds))
        self.assertIn("v[DRAWING_ROW] = Strings.get(", settings)
        self.assertIn("case DRAWING_ROW:", settings)
        self.assertIn("Prefs.setDrawing(Prefs.DRAWINGS[(at + dir + Prefs.DRAWINGS.length) % Prefs.DRAWINGS.length]);", settings)
        for path in [APP / "res/values/strings.xml", *sorted((APP / "res").glob("values-*/strings.xml"))]:
            strings = ElementTree.parse(path)
            for name in ("drawing", "drawing_auto", "drawing_smooth", "drawing_light"):
                with self.subTest(locale=path.parent.name, name=name):
                    self.assertTrue(strings.find(f"string[@name='{name}']").text)


if __name__ == "__main__":
    unittest.main()
