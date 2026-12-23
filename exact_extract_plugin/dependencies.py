"""Verificação e instalação do exactextract no Python do QGIS."""

import importlib
import os
import re
import site
import sys
import sysconfig
from importlib import metadata

from qgis.PyQt.QtCore import QObject, QProcess, pyqtSignal

PACKAGE = "exactextract"
MINIMUM_VERSION = (0, 3, 0)
REQUIREMENT = PACKAGE + ">=" + ".".join(map(str, MINIMUM_VERSION))


def enable_user_site():
    """Inclui a pasta de pacotes do usuário no caminho de busca do Python.

    Sem permissão de escrita na pasta do QGIS, o pip instala na pasta do
    usuário. O Python só a reconhece se ela já existir quando o QGIS abre.
    """
    path = site.getusersitepackages()
    if os.path.isdir(path) and path not in sys.path:
        # Entra no fim da lista: os pacotes do próprio QGIS têm precedência.
        site.addsitedir(path)
    importlib.invalidate_caches()


def installed_version():
    """Versão instalada como tupla, ou None. Não importa a biblioteca."""
    enable_user_site()
    try:
        text = metadata.version(PACKAGE)
    except metadata.PackageNotFoundError:
        return None
    numbers = [int(n) for n in re.findall(r"\d+", text)[:3]]
    return tuple(numbers + [0] * (3 - len(numbers)))


def is_satisfied():
    version = installed_version()
    return version is not None and version >= MINIMUM_VERSION


def load_error():
    """Tenta carregar a biblioteca e devolve a mensagem de erro, se houver."""
    if not is_satisfied():
        return f"{REQUIREMENT} não encontrado"
    try:
        importlib.import_module(PACKAGE)
    except (ImportError, OSError) as error:
        return str(error)
    return None


def python_executable():
    """Localiza o interpretador; no Windows, sys.executable é o próprio QGIS."""
    if os.name == "nt":
        candidates = [os.path.join(sys.prefix, "python.exe")]
    else:
        candidates = [os.path.join(sys.prefix, "bin", "python3")]
    candidates.append(
        os.path.join(
            sysconfig.get_config_var("BINDIR") or "",
            os.path.basename(candidates[0]),
        )
    )
    candidates.append(sys.executable)
    for candidate in candidates:
        if (
            candidate
            and os.path.isfile(candidate)
            and os.path.basename(candidate).lower().startswith("python")
        ):
            return candidate
    return None


class Installer(QObject):
    """Executa o pip em segundo plano e informa (sucesso, saída) ao terminar."""

    finished = pyqtSignal(bool, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._process = None

    def is_running(self):
        return self._process is not None

    def start(self):
        if self.is_running():
            return
        python = python_executable()
        if python is None:
            self.finished.emit(False, "O Python do QGIS não foi localizado.")
            return
        self._process = QProcess(self)
        self._process.setProcessChannelMode(
            QProcess.ProcessChannelMode.MergedChannels
        )
        self._process.finished.connect(self._on_finished)
        self._process.errorOccurred.connect(self._on_error)
        self._process.start(
            python,
            [
                "-m",
                "pip",
                "install",
                "--no-input",
                "--disable-pip-version-check",
                REQUIREMENT,
            ],
        )

    def cancel(self):
        process, self._process = self._process, None
        if process is not None:
            process.blockSignals(True)
            process.kill()
            process.waitForFinished(3000)
            process.deleteLater()

    def _take_output(self):
        process, self._process = self._process, None
        output = bytes(process.readAll()).decode("utf-8", errors="replace")
        process.deleteLater()
        return output.strip()

    def _on_finished(self, exit_code, exit_status):
        if self._process is None:
            return
        success = (
            exit_status == QProcess.ExitStatus.NormalExit and exit_code == 0
        )
        self.finished.emit(success, self._take_output())

    def _on_error(self, error):
        # Os demais erros também emitem finished().
        if error != QProcess.ProcessError.FailedToStart or self._process is None:
            return
        message = self._process.errorString()
        self._take_output()
        self.finished.emit(False, message)
