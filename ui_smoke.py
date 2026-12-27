"""Exercise Tk without host permissions, network access or persistent state."""
import os
import tempfile

with tempfile.TemporaryDirectory() as home:
    os.environ["HOME"] = home
    import deploy
    deploy.install()
    import interface
    root = interface.tk.Tk()
    app = interface.App(root)
    root.update()
    buttons = [c.cget("text") for c in app.frame.winfo_children()
               if isinstance(c, interface.ttk.Button)]
    if len(buttons) != 6:
        raise RuntimeError("Missing launcher controls")
    app.preferences()
    root.update()
    app.devices()
    app.home()
    root.update()
    app.close()
    print("Tk launcher navigation passed")
