"""Optional GUI smoke test. Run with installed PySide6 on the student's PC.
Creates only temporary account/database; screenshot output does not contain real personal data.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QSettings
import accounts
import app_context
import design
import expert_system
from main import MainWindow


def main():
    app = QApplication(sys.argv)
    design.load_fonts()
    app.setFont(design.make_font(15))
    app.setStyleSheet(design.stylesheet())
    # Basic typography assertions in the actual Qt runtime.
    assert design.label('Sample text', 13).font().pixelSize() >= 15
    assert design.label('Long explanation for the report', 11, mono=True, wrap=True).font().pixelSize() >= 14
    assert design.AppButton('Save').font().pixelSize() >= 14
    assert design.FormField('Name').edit.font().pixelSize() >= 15
    assert design.Select(['Example']).font().pixelSize() >= 14
    output = Path("ui_check").resolve()
    output.mkdir(exist_ok=True)
    with TemporaryDirectory() as temp:
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, temp)
        accounts.DATA = Path(temp)
        app_context.DATA = Path(temp)
        window = MainWindow()
        try:
            window.resize(1440, 900)
            window.show()
            app.processEvents()
            pages = ["home", "archive", "about", "signin", "signup", "recovery"]
            for key in pages:
                window.go(key)
                window.pages[key][0].refresh()
                app.processEvents()
                if not window.grab().save(str(output / f"{key}.png")):
                    raise RuntimeError(f"Unable to save {key}")
                print("PASS", key)
            user_id = window.ctx.accounts.register("Demo Student", "student@example.test", "DemoPassword123", "DemoPassword123")
            window.login(user_id)
            *_, run_id = expert_system.compute_results(window.ctx.conn)
            window.ctx.selected_run_id = run_id
            for key in ["profile","settings","tracks","expert","analytics","recommendations","history","reports","releases"]:
                window.go(key)
                window.pages[key][0].refresh()
                app.processEvents()
                if not window.grab().save(str(output / f"{key}.png")):
                    raise RuntimeError(f"Unable to save {key}")
                page, area, _ = window.pages[key]
                print("PASS", key, f"workspace={area.viewport().width()} content={page.inner.width()}")
                assert page.inner.width() >= min(area.viewport().width()-30, 1500)*0.9, key + " workspace unexpectedly narrow"
            for width,height in [(1280,720),(1920,1080)]:
                window.resize(width,height)
                for key in ["expert","analytics","history","settings","recommendations","reports","releases"]:
                    window.go(key)
                    app.processEvents()
                    if not window.grab().save(str(output / f"{key}_{width}.png")):
                        raise RuntimeError(f"Unable to save {key} at {width}")
            window.logout()
            assert window.ctx.is_guest and window.current == "home"
            print("PASS logout")
        finally:
            window.close()
            window.ctx.accounts.conn.close()
    print(f"Screenshots: {output}")


if __name__ == "__main__":
    main()
