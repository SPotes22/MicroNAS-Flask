'''
microNAS - Servidor de Archivos Básico en Red
Copyright (C) 2025 Santiago Potes Giraldo
SPDX-License-Identifier: GPL-3.0-or-later

Este archivo es parte de microNAS.

microNAS is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program. If not, see <https://www.gnu.org/licenses/>.
'''

from functools import wraps
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, abort, request, redirect, url_for, send_from_directory, render_template_string
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.utils import secure_filename
from flask_bcrypt import Bcrypt
import os
import secrets

AQUI = Path(__file__).resolve().parent
load_dotenv(AQUI / '.env')

app = Flask(__name__)
# Sin SECRET_KEY en .env se usa una al azar: las sesiones se cierran al reiniciar, pero nadie puede fabricarlas
app.secret_key = os.environ.get('SECRET_KEY') or secrets.token_hex(32)
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'  # otra página no puede borrar ni subir con tu sesión
bcrypt = Bcrypt(app)
login_manager = LoginManager(app)

UPLOAD_FOLDER = os.environ.get('CARPETA') or str(AQUI / 'archivos')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# USUARIOS DE PRUEBA. Para usarlo de verdad, cambia las claves en .env
usuarios = {
    'admin': {'password': bcrypt.generate_password_hash(os.environ.get('ADMIN_CLAVE') or 'Ng1}vaS{tMPgx8tD').decode('utf-8'), 'rol': 'administrator'},
    'cliente': {'password': bcrypt.generate_password_hash(os.environ.get('CLIENTE_CLAVE') or 'cliente123').decode('utf-8'), 'rol': 'cliente'},
    'usuario': {'password': bcrypt.generate_password_hash(os.environ.get('USUARIO_CLAVE') or 'usuario123').decode('utf-8'), 'rol': 'usuario'},
}

# MODELO DE USUARIO
class Usuario(UserMixin):
    def __init__(self, username):
        self.id = username
        self.rol = usuarios[username]['rol']

@login_manager.user_loader
def load_user(user_id):
    if user_id in usuarios:
        return Usuario(user_id)
    return None

def solo(*roles):
    """Deja pasar solo a esos roles; a los demás les responde 403."""
    def envolver(vista):
        @wraps(vista)
        @login_required
        def revisada(*args, **kwargs):
            if current_user.rol not in roles:
                return 'No tienes permiso', 403
            return vista(*args, **kwargs)
        return revisada
    return envolver

def publicados():
    return sorted(f.name for f in os.scandir(UPLOAD_FOLDER) if f.is_file(follow_symlinks=False))

# LOGIN
@app.route('/', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        user = request.form['usuario']
        password = request.form['clave']
        if user in usuarios and bcrypt.check_password_hash(usuarios[user]['password'], password):
            login_user(Usuario(user))
            return redirect(url_for('inicio'))
        return 'Credenciales inválidas'
    return '''
    <form method="post">
        Usuario: <input name="usuario"><br>
        Contraseña: <input type="password" name="clave"><br>
        <input type="submit" value="Entrar">
    </form>
    '''

# CERRAR SESIÓN
@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

# PÁGINA PRINCIPAL
@app.route('/inicio')
@login_required
def inicio():
    return render_template_string("""
    <h2>Bienvenido {{current_user.id}} ({{current_user.rol}})</h2>
    <ul>
        <li><a href="/listar">Listar archivos</a></li>
        {% if current_user.rol != 'usuario' %}
        <li><a href="/subir">Subir archivo</a></li>
        {% endif %}
        {% if current_user.rol == 'administrator' %}
        <li><a href="/eliminar">Eliminar archivos</a></li>
        {% endif %}
        <li><a href="/logout">Cerrar sesión</a></li>
    </ul>
    """, current_user=current_user)

# SUBIR ARCHIVOS
@app.route('/subir', methods=['GET', 'POST'])
@solo('administrator', 'cliente')
def subir():
    if request.method == 'POST':
        archivo = request.files['archivo']
        nombre = secure_filename(archivo.filename)
        if not nombre:
            return 'Ese nombre de archivo no sirve', 400
        archivo.save(os.path.join(UPLOAD_FOLDER, nombre))
        return 'Archivo subido'
    return '<form method="post" enctype="multipart/form-data">Archivo: <input type="file" name="archivo"><input type="submit"></form>'

# LISTAR ARCHIVOS
@app.route('/listar')
@login_required
def listar():
    return render_template_string("""
    <ul>{% for f in archivos %}<li><a href="{{ url_for('descargar', nombre=f) }}">{{ f }}</a></li>{% endfor %}</ul>
    <a href="/inicio">Volver</a>
    """, archivos=publicados())

# DESCARGAR ARCHIVO
@app.route('/descargar/<nombre>')
@login_required
def descargar(nombre):
    # Se baja, no se abre: un .html subido por alguien correría con tu sesión
    return send_from_directory(UPLOAD_FOLDER, nombre, as_attachment=True)

# ELIMINAR ARCHIVOS (solo admin)
@app.route('/eliminar', methods=['GET', 'POST'])
@solo('administrator')
def eliminar():
    if request.method == 'POST':
        archivo = request.form['archivo']
        if archivo not in publicados():  # solo lo que está en la lista: así no hay forma de salir de la carpeta
            abort(404)
        os.remove(os.path.join(UPLOAD_FOLDER, archivo))
        return render_template_string('{{ archivo }} eliminado', archivo=archivo)
    return render_template_string("""
    <form method="post">
        <select name="archivo">{% for f in archivos %}<option value="{{ f }}">{{ f }}</option>{% endfor %}</select>
        <input type="submit" value="Eliminar">
    </form><a href="/inicio">Volver</a>
    """, archivos=publicados())

if __name__ == '__main__':
    app.run(host=os.environ.get('HOST') or '0.0.0.0', port=int(os.environ.get('PORT') or 8000))
