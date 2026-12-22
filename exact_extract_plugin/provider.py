from qgis.core import QgsProcessingProvider
from .algorithm import ExactExtractAlgorithm


class ExactExtractProvider(QgsProcessingProvider):
    def loadAlgorithms(self):
        self.addAlgorithm(ExactExtractAlgorithm())

    def id(self):
        return "exactextract_provider"

    def name(self):
        return "Exact Extract"

    def longName(self):
        return "Exact Extract - Estatísticas Zonais Rápidas"