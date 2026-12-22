import importlib
import os
import sys
import sysconfig

from qgis.PyQt.QtCore import QProcess, QTimer
from qgis.PyQt.QtGui import QAction
from qgis.PyQt.QtWidgets import QMessageBox
from qgis.core import QgsApplication
from .provider import ExactExtractProvider


def classFactory(iface):
    return ExactExtractPlugin(iface)


class ExactExtractPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.provider = None
        self.install_action = None
        self.install_process = None

    def initProcessing(self):
        self.provider = ExactExtractProvider()
        QgsApplication.processingRegistry().addProvider(self.provider)

    def initGui(self):
        self.initProcessing()
        self.install_action = QAction(
            "Instalar dependências do Exact Extract", self.iface.mainWindow()
        )
        self.install_action.triggered.connect(self.installDependencies)
        self.iface.addPluginToMenu("Exact Extract", self.install_action)

        if self._missing_dependencies():
            QTimer.singleShot(0, self._offer_dependency_installation)

    def unload(self):
        if self.install_action:
            self.iface.removePluginMenu("Exact Extract", self.install_action)
            self.install_action = None
        if self.provider:
            QgsApplication.processingRegistry().removeProvider(self.provider)
            self.provider = None

    @staticmethod
    def _missing_dependencies():
        modules = {
            "exactextract": "exactextract",
            "pandas": "pandas",
        }
        missing = []
        for package, module in modules.items():
            try:
                importlib.import_module(module)
            except (ImportError, OSError):
                missing.append(package)
        return missing

    def _offer_dependency_installation(self):
        missing = self._missing_dependencies()
        if not missing:
            return

        response = QMessageBox.question(
            self.iface.mainWindow(),
            "Dependências do Exact Extract",
            "As bibliotecas "
            + ", ".join(missing)
            + " não estão disponíveis no Python do QGIS. "
            "Deseja instalá-las agora? É necessário acesso à internet.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if response == QMessageBox.StandardButton.Yes:
            self._start_dependency_installation()

    def installDependencies(self, _checked=False):
        missing = self._missing_dependencies()
        if not missing:
            QMessageBox.information(
                self.iface.mainWindow(),
                "Dependências do Exact Extract",
                "exactextract e pandas já estão disponíveis.",
            )
            return

        response = QMessageBox.question(
            self.iface.mainWindow(),
            "Instalar dependências",
            "O instalador baixará exactextract>=0.3.0 e pandas para o "
            "ambiente Python do QGIS. Deseja continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if response != QMessageBox.StandardButton.Yes:
            return

        self._start_dependency_installation()

    def _start_dependency_installation(self):
        python = self._python_executable()
        process = QProcess(self.iface.mainWindow())
        process.finished.connect(self._on_install_finished)
        process.errorOccurred.connect(self._on_install_error)
        self.install_process = process
        if self.install_action:
            self.install_action.setEnabled(False)
        self.iface.mainWindow().statusBar().showMessage(
            "Baixando e instalando dependências do Exact Extract..."
        )

        process.start(
            python,
            [
                "-m",
                "pip",
                "install",
                "exactextract>=0.3.0",
                "pandas",
            ],
        )

    @staticmethod
    def _python_executable():
        executable_name = "python.exe" if os.name == "nt" else "python3"
        candidates = [
            os.path.join(sys.prefix, executable_name)
            if os.name == "nt"
            else os.path.join(sys.prefix, "bin", executable_name),
            os.path.join(sysconfig.get_config_var("BINDIR") or "", executable_name),
            sys.executable,
        ]
        for candidate in candidates:
            if (
                candidate
                and os.path.isfile(candidate)
                and os.path.basename(candidate).lower().startswith("python")
            ):
                return candidate
        return sys.executable

    def _on_install_finished(self, exit_code, _exit_status):
        process = self.install_process
        if process is None:
            return

        output = bytes(process.readAllStandardOutput()).decode(
            "utf-8", errors="replace"
        )
        errors = bytes(process.readAllStandardError()).decode(
            "utf-8", errors="replace"
        )
        self.install_process = None
        if self.install_action:
            self.install_action.setEnabled(True)
        process.deleteLater()
        self.iface.mainWindow().statusBar().clearMessage()

        details = "\n".join(
            part for part in (output.strip(), errors.strip()) if part
        )
        missing = self._missing_dependencies()
        if exit_code == 0 and not missing:
            QMessageBox.information(
                self.iface.mainWindow(),
                "Instalação concluída",
                "As dependências foram instaladas. Reinicie o QGIS antes de "
                "executar o algoritmo.",
            )
            return

        message = (
            "Não foi possível instalar ou carregar: "
            + ", ".join(missing or ["as dependências"])
            + ". Verifique a conexão, as permissões e o log do pip."
        )
        if details:
            message += "\n\nSaída do instalador:\n" + details
        QMessageBox.warning(
            self.iface.mainWindow(), "Falha na instalação", message
        )

    def _on_install_error(self, error):
        if error != QProcess.ProcessError.FailedToStart:
            return

        process = self.install_process
        if process is None:
            return
        message = process.errorString()
        self.install_process = None
        if self.install_action:
            self.install_action.setEnabled(True)
        process.deleteLater()
        self.iface.mainWindow().statusBar().clearMessage()
        QMessageBox.warning(
            self.iface.mainWindow(),
            "Falha na instalação",
            "Não foi possível iniciar o Python/pip do QGIS: " + message,
        )