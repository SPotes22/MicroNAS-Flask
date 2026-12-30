import os
import tempfile
import unittest
from io import BytesIO
from pathlib import Path

BASE = Path(tempfile.mkdtemp(prefix="micronas-"))
CLAVES = {"admin": "a-prueba", "cliente": "c-prueba", "usuario": "u-prueba"}
os.environ.update(SECRET_KEY="solo-para-pruebas", CARPETA=str(BASE / "archivos"),
                  ADMIN_CLAVE=CLAVES["admin"], CLIENTE_CLAVE=CLAVES["cliente"], USUARIO_CLAVE=CLAVES["usuario"])
from flask import Flask
from flask.sessions import SecureCookieSessionInterface

import servidor


class MicroNAS(unittest.TestCase):
    def setUp(self):
        self.archivos = BASE / "archivos"
        for f in self.archivos.iterdir():
            f.unlink()
        (self.archivos / "a.txt").write_text("hola")
        self.fuera = BASE / "fuera.txt"
        self.fuera.write_text("x")

    def entrar(self, usuario):
        c = servidor.app.test_client()
        self.assertEqual(c.post("/", data={"usuario": usuario, "clave": CLAVES[usuario]}).status_code, 302)
        return c

    def subir(self, c, nombre="b.txt"):
        return c.post("/subir", data={"archivo": (BytesIO(b"x"), nombre)}).status_code

    def test_no_se_borra_fuera_de_la_carpeta(self):
        c = self.entrar("admin")
        for n in ("../fuera.txt", "..\\fuera.txt", "./../fuera.txt", "../archivos/../fuera.txt", str(self.fuera), "", ".", "./a.txt"):
            self.assertEqual(c.post("/eliminar", data={"archivo": n}).status_code, 404, n)
        self.assertTrue(self.fuera.exists() and (self.archivos / "a.txt").exists())
        self.assertEqual(c.post("/eliminar", data={"archivo": "a.txt"}).status_code, 200)
        self.assertFalse((self.archivos / "a.txt").exists())

    def test_permisos_por_rol(self):
        for usuario, sube, borra in (("usuario", 403, 403), ("cliente", 200, 403), ("admin", 200, 200)):
            c = self.entrar(usuario)
            self.assertEqual(c.get("/listar").status_code, 200)
            self.assertEqual((self.subir(c), c.get("/eliminar").status_code), (sube, borra), usuario)
        self.assertEqual(servidor.app.test_client().get("/eliminar").status_code, 401)

    def test_sesion_fabricada_con_la_llave_vieja(self):
        falsa = Flask("x")
        falsa.secret_key = "YOUR_SECRET_APP_KEY"
        galleta = SecureCookieSessionInterface().get_signing_serializer(falsa).dumps({"_user_id": "admin", "_fresh": True})
        c = servidor.app.test_client()
        c.set_cookie("session", galleta)
        self.assertEqual(c.get("/eliminar").status_code, 401)

    def test_los_archivos_se_bajan_y_los_nombres_se_escapan(self):
        (self.archivos / "x.html").write_text("<script>1</script>")
        c = self.entrar("admin")
        with c.get("/descargar/x.html") as r:
            self.assertIn("attachment", r.headers["Content-Disposition"])
        original, servidor.publicados = servidor.publicados, lambda: ["<b>&.txt"]
        try:
            for ruta in ("/listar", "/eliminar"):
                self.assertNotIn("<b>", c.get(ruta).text)
        finally:
            servidor.publicados = original

    def test_nombre_vacio(self):
        self.assertEqual(self.subir(self.entrar("admin"), "///"), 400)


if __name__ == "__main__":
    unittest.main()
