import json
from exactextract import exact_extract
from qgis.PyQt.QtCore import QCoreApplication, QVariant
from qgis.core import (
    QgsFeature,
    QgsFeatureSink,
    QgsField,
    QgsFields,
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingFeedback,
    QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFeatureSource,
    QgsProcessingParameterRasterLayer,
    QgsProcessingParameterString,
)


class ExactExtractAlgorithm(QgsProcessingAlgorithm):
    INPUT_VECTOR = "INPUT_VECTOR"
    INPUT_RASTER = "INPUT_RASTER"
    STATS = "STATS"
    OUTPUT = "OUTPUT"

    def tr(self, string):
        return QCoreApplication.translate("Processing", string)

    def createInstance(self):
        return ExactExtractAlgorithm()

    def name(self):
        return "exactextract_zonal"

    def displayName(self):
        return self.tr("Estatísticas Zonais Rápidas (Exact Extract)")

    def group(self):
        return self.tr("Análise Raster")

    def groupId(self):
        return "rasteranalysis"

    def shortHelpString(self):
        return self.tr(
            "Calcula estatísticas zonais de alta performance usando o pacote exactextract.\n\n"
            "Estatísticas suportadas (separadas por vírgula): mean, sum, count, min, max, median, mode, stdev, variance."
        )

    def initAlgorithm(self, config=None):
        self.addParameter(
            QgsProcessingParameterFeatureSource(
                self.INPUT_VECTOR,
                self.tr("Camada Vetorial de Polígonos"),
                [QgsProcessing.TypeVectorPolygon],
            )
        )

        self.addParameter(
            QgsProcessingParameterRasterLayer(
                self.INPUT_RASTER, self.tr("Camada Raster")
            )
        )

        self.addParameter(
            QgsProcessingParameterString(
                self.STATS,
                self.tr("Estatísticas (separadas por vírgula)"),
                defaultValue="mean, count, sum",
            )
        )

        self.addParameter(
            QgsProcessingParameterFeatureSink(
                self.OUTPUT,
                self.tr("Resultado das Estatísticas"),
                QgsProcessing.TypeVectorPolygon,
            )
        )

    def processAlgorithm(self, parameters, context, feedback):
        source = self.parameterAsSource(parameters, self.INPUT_VECTOR, context)
        raster_layer = self.parameterAsRasterLayer(
            parameters, self.INPUT_RASTER, context
        )
        stats_str = self.parameterAsString(parameters, self.STATS, context)

        if source is None:
            raise QgsProcessingException(
                self.invalidSourceError(parameters, self.INPUT_VECTOR)
            )
        if raster_layer is None:
            raise QgsProcessingException(
                self.invalidRasterError(parameters, self.INPUT_RASTER)
            )

        raster_path = raster_layer.source().split("|")[0]
        stats_list = [s.strip() for s in stats_str.split(",") if s.strip()]

        features_json = []
        qgis_features = []

        total_feats = source.featureCount()
        for idx, feat in enumerate(source.getFeatures()):
            if feedback.isCanceled():
                return {}

            geom = feat.geometry()
            if geom.isNull() or geom.isEmpty():
                continue

            qgis_features.append(feat)
            features_json.append(
                {
                    "type": "Feature",
                    "geometry": json.loads(geom.asJson()),
                    "properties": {},
                }
            )

            if total_feats > 0 and idx % 2000 == 0:
                feedback.setProgress(int((idx / total_feats) * 30))

        feedback.pushInfo(
            f"Executando exactextract para {len(features_json)} feições..."
        )

        try:
            resultados = exact_extract(
                raster_path, features_json, stats_list, output="pandas"
            )
        except Exception as e:
            raise QgsProcessingException(f"Erro no exactextract: {str(e)}")

        feedback.setProgress(70)

        output_fields = QgsFields(source.fields())
        for stat in stats_list:
            output_fields.append(QgsField(stat, QVariant.Double))

        (sink, dest_id) = self.parameterAsSink(
            parameters,
            self.OUTPUT,
            context,
            output_fields,
            source.wkbType(),
            source.sourceCrs(),
        )

        if sink is None:
            raise QgsProcessingException(
                self.invalidSinkError(parameters, self.OUTPUT)
            )

        feedback.pushInfo("Gravando feições de saída...")
        total_valid = len(qgis_features)
        
        for idx, (orig_feat, (_, row)) in enumerate(
            zip(qgis_features, resultados.iterrows())
        ):
            if feedback.isCanceled():
                return {}

            new_feat = QgsFeature(output_fields)
            new_feat.setGeometry(orig_feat.geometry())

            attrs = list(orig_feat.attributes())
            for stat in stats_list:
                val = row.get(stat, None)
                attrs.append(None if (val is None or val != val) else float(val))

            new_feat.setAttributes(attrs)
            sink.addFeature(new_feat, QgsFeatureSink.FastInsert)

            if total_valid > 0 and idx % 2000 == 0:
                feedback.setProgress(70 + int((idx / total_valid) * 30))

        feedback.setProgress(100)
        return {self.OUTPUT: dest_id}