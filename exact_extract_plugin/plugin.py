import site
import sys

from qgis.PyQt.QtGui import QAction
from qgis.PyQt.QtWidgets import QMessageBox, QPushButton
from qgis.core import Qgis, QgsApplication

from . import dependencies
from .provider import ExactExtractProvider

MENU = "Exact Extract"


class ExactExtractPlugin:
    def __init__(self, iface):
        # iface é None quando o plugin é carregado pelo qgis_process.
        self.iface = iface
        self.provider = None
        self.install_action = None
        self.installer = None
        self.message_item = None

    def initProcessing(self):
        self.provider = ExactExtractProvider()
        QgsApplication.processingRegistry().addProvider(self.provider)

    def initGui(self):
        self.initProcessing()

        self.installer = dependencies.Installer(self.iface.mainWindow())
        self.installer.finished.connect(self._on_install_finished)

        self.install_action = QAction(
            "Instalar dependências do Exact Extract", self.iface.mainWindow()
        )
        self.install_action.triggered.connect(self.installDependencies)
        self.iface.addPluginToMenu(MENU, self.install_action)

        if not dependencies.is_satisfied():
            self._notify_missing_dependency()

    def unload(self):
        self._dismiss_message()
        if self.installer:
            self.installer.cancel()
            self.installer.deleteLater()
            self.installer = None
        if self.install_action:
            self.iface.removePluginMenu(MENU, self.install_action)
            self.install_action.deleteLater()
            self.install_action = None
        if self.provider:
            QgsApplication.processingRegistry().removeProvider(self.provider)
            self.provider = None

    def _notify_missing_dependency(self):
        bar = self.iface.messageBar()
        item = bar.createMessage(
            MENU, f"É necessário instalar {dependencies.REQUIREMENT}."
        )
        button = QPushButton("Instalar...", item)
        button.clicked.connect(self.installDependencies)
        item.layout().addWidget(button)
        self.message_item = bar.pushWidget(item, Qgis.MessageLevel.Warning)

    def _dismiss_message(self):
        item, self.message_item = self.message_item, None
        if item is None:
            return
        try:
            self.iface.messageBar().popWidget(item)
        except RuntimeError:
            pass  # o usuário já fechou o aviso e o Qt destruiu o objeto

    def installDependencies(self, _checked=False):
        if self.installer.is_running():
            return
        parent = self.iface.mainWindow()
        if dependencies.load_error() is None:
            QMessageBox.information(
                parent,
                "Dependências do Exact Extract",
                "O exactextract já está disponível.",
            )
            return

        response = QMessageBox.question(
            parent,
            "Instalar dependências",
            f"O pip baixará {dependencies.REQUIREMENT} para o ambiente Python "
            "do QGIS. É necessário acesso à internet. Deseja continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if response != QMessageBox.StandardButton.Yes:
            return

        self._dismiss_message()
        self.install_action.setEnabled(False)
        parent.statusBar().showMessage("Instalando o exactextract...")
        self.installer.start()

    def _on_install_finished(self, success, output):
        parent = self.iface.mainWindow()
        self.install_action.setEnabled(True)
        parent.statusBar().clearMessage()

        error = dependencies.load_error() if success else None
        if success and error is None:
            QMessageBox.information(
                parent,
                "Instalação concluída",
                "O exactextract foi instalado e o algoritmo já pode ser usado.",
            )
            return

        box = QMessageBox(parent)
        if success:
            box.setIcon(QMessageBox.Icon.Information)
            box.setWindowTitle("Reinicie o QGIS")
            box.setText(
                "O pip concluiu a instalação, mas a biblioteca ainda não pôde ser "
                "carregada nesta sessão. Reinicie o QGIS antes de executar o "
                "algoritmo. Se o aviso persistir, consulte 'Mostrar detalhes'."
            )
            output = (
                f"Erro ao carregar: {error}\nPython do QGIS: {sys.version}\n"
                f"Pasta do usuário: {site.getusersitepackages()}\n\n{output}"
            )
        else:
            text = (
                "Não foi possível instalar o exactextract. Verifique a conexão, "
                "as permissões e a saída do pip em 'Mostrar detalhes'."
            )
            if "externally-managed-environment" in output:
                text = (
                    "O Python deste sistema é gerenciado pela distribuição Linux "
                    "e não aceita instalação direta pelo pip. Instale o "
                    "exactextract pelo gerenciador de pacotes ou use um QGIS "
                    "instalado via conda-forge."
                )
            box.setIcon(QMessageBox.Icon.Warning)
            box.setWindowTitle("Falha na instalação")
            box.setText(text)
        if output:
            box.setDetailedText(output)
        box.exec()
