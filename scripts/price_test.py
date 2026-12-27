"""Exercise the actual Tk pricing worker with an injected clipboard reader."""
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
folder=tempfile.TemporaryDirectory(prefix="Orb Price Vision RU ")
os.environ["ORB_PRICE_VISION_HOME"]=folder.name
import main
from price_sources import NinjaPrices

app=main.Vision()
app.ninja._cache=NinjaPrices("Standard",rates={"chaos":20,"exalted":300},by_name={"greater chaos orb":(.25,"Currency")})
sample="Класс предмета: Валюта\nРедкость: Валюта\nБольшая сфера хаоса\n--------\nРазмер стопки: 8/10"
with patch.object(app.root,"clipboard_get",return_value=sample) as reader:
    app.root.after(50,app.clip_action)
    app.root.after(1500,app.root.quit)
    app.root.mainloop()
    reader.assert_called_once_with()
    assert app.loot.total_divine==2 and len(app.loot.entries)==1
    assert "Большая сфера хаоса" in app.title_lbl["text"]
    assert "2 бож." in app.body["text"]
    print(app.title_lbl["text"],app.body["text"])
app.exit_app()
main.logging.shutdown()
