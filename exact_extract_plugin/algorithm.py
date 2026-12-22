import json
from qgis.PyQt.QtCore import QCoreApplication, QMetaType
from qgis.core import (
    Qgis,
    QgsCoordinateTransform,
    QgsCsException,
    QgsFeature,
    QgsFeatureSink,
    QgsField,
    QgsFields,
    QgsGeometry,
    QgsProcessingAlgorithm,
    QgsProcessingException,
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
    FEATURE_BATCH_SIZE = 500
    SUPPORTED_STATS = {
        "mean",
        "sum",
        "count",
        "min",
        "max",
        "median",
        "mode",
        "stdev",
        "variance",
    }

    def tr(self, string):
        return QCoreApplication.translate("Processing", string)

    def createInstance(self):
        return ExactExtractAlgorithm()

    def name(self):
        return "exactextract_zonal"

    def displayName(self):
        return self.tr("Estatísticas Zonais (Exact Extract)")

    def group(self):
        return self.tr("Análise Raster")

    def groupId(self):
        return "rasteranalysis"

    def shortHelpString(self):
        return self.tr(
            "Calcula estatísticas zonais rápidas usando exactextract.\n"
            "Métricas suportadas: mean, sum, count, min, max, median, mode, stdev, "
            "variance. Vetor e raster podem estar em CRS diferentes; as geometrias "
            "são reprojetadas para o CRS do raster. O processamento ocorre em lotes "
            "para limitar o uso de memória."
        )

    def initAlgorithm(self, config=None):
        self.addParameter(
            QgsProcessingParameterFeatureSource(
                self.INPUT_VECTOR,
                self.tr("Camada Vetorial de Polígonos"),
                [Qgis.ProcessingSourceType.VectorPolygon],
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
                Qgis.ProcessingSourceType.VectorPolygon,
            )
        )

    def processAlgorithm(self, parameters, context, feedback):
        try:
            from exactextract import exact_extract
            import pandas
        except ImportError as error:
            raise QgsProcessingException(
                "Dependência ausente. Instale exactextract>=0.3.0 e pandas "
                "no ambiente Python usado pelo QGIS 4.2, pelo menu "
                "'Exact Extract > Instalar dependências do Exact Extract'."
            ) from error

        source = self.parameterAsSource(parameters, self.INPUT_VECTOR, context)
        raster_layer = self.parameterAsRasterLayer(
            parameters, self.INPUT_RASTER, context
        )
        stats_str = self.parameterAsString(parameters, self.STATS, context)

        if source is None:
            raise QgsProcessingException(self.invalidSourceError(parameters, self.INPUT_VECTOR))
        if raster_layer is None:
            raise QgsProcessingException(self.invalidRasterError(parameters, self.INPUT_RASTER))

        raster_path = raster_layer.source().split("|")[0]
        stats_list = [stat.strip().lower() for stat in stats_str.split(",") if stat.strip()]
        if not stats_list:
            raise QgsProcessingException("Informe pelo menos uma estatística.")

        unsupported_stats = sorted(set(stats_list) - self.SUPPORTED_STATS)
        if unsupported_stats:
            raise QgsProcessingException(
                "Estatísticas não suportadas: "
                + ", ".join(unsupported_stats)
                + ". Opções: "
                + ", ".join(sorted(self.SUPPORTED_STATS))
                + "."
            )

        if len(stats_list) != len(set(stats_list)):
            raise QgsProcessingException("A lista contém estatísticas repetidas.")

        source_fields = QgsFields(source.fields())
        existing_names = {field.name().casefold() for field in source_fields}
        collisions = [
            stat for stat in stats_list if stat.casefold() in existing_names
        ]
        if collisions:
            raise QgsProcessingException(
                "A camada já contém campo(s) com nome de estatística: "
                + ", ".join(collisions)
                + ". Renomeie esses campos ou escolha outras estatísticas."
            )

        source_crs = source.sourceCrs()
        raster_crs = raster_layer.crs()
        if not source_crs.isValid() or not raster_crs.isValid():
            raise QgsProcessingException(
                "A camada vetorial e o raster precisam ter um CRS definido."
            )

        coordinate_transform = QgsCoordinateTransform(
            source_crs, raster_crs, context.transformContext()
        )

        output_fields = QgsFields(source_fields)
        for stat in stats_list:
            output_fields.append(QgsField(stat, QMetaType.Type.Double))

        (sink, dest_id) = self.parameterAsSink(
            parameters,
            self.OUTPUT,
            context,
            output_fields,
            source.wkbType(),
            source_crs,
        )
        if sink is None:
            raise QgsProcessingException(
                self.invalidSinkError(parameters, self.OUTPUT)
            )

        total_features = source.featureCount()
        processed_features = 0
        batch_features = []
        batch_json = []

        def process_batch():
            if not batch_features:
                return True

            feedback.pushInfo(
                f"Executando exactextract para {len(batch_features)} feições..."
            )
            progress_start = feedback.progress()
            progress_end = (
                min(100.0, processed_features * 100.0 / total_features)
                if total_features > 0
                else min(95.0, progress_start + 10.0)
            )

            def report_progress(fraction, _message):
                if feedback.isCanceled():
                    raise RuntimeError("Processamento cancelado.")
                feedback.setProgress(
                    progress_start + (progress_end - progress_start) * fraction
                )

            try:
                results = exact_extract(
                    raster_path,
                    batch_json,
                    stats_list,
                    output="pandas",
                    progress=report_progress,
                )
            except Exception as error:
                if feedback.isCanceled():
                    return False
                raise QgsProcessingException(
                    f"Erro no exactextract: {error}"
                ) from error

            if len(results) != len(batch_features):
                raise QgsProcessingException(
                    "O exactextract retornou uma quantidade inesperada de resultados."
                )

            for original_feature, (_, row) in zip(batch_features, results.iterrows()):
                if feedback.isCanceled():
                    return False

                output_feature = QgsFeature(output_fields)
                output_feature.setGeometry(original_feature.geometry())
                attributes = list(original_feature.attributes())
                for stat in stats_list:
                    value = row.get(stat)
                    attributes.append(None if pandas.isna(value) else float(value))

                output_feature.setAttributes(attributes)
                if not sink.addFeature(output_feature, QgsFeatureSink.FastInsert):
                    raise QgsProcessingException(
                        f"Falha ao gravar a feição de saída: {sink.lastError()}"
                    )

            batch_features.clear()
            batch_json.clear()
            if total_features > 0:
                feedback.setProgress(progress_end)
            return True

        for feature in source.getFeatures():
            if feedback.isCanceled():
                return {}

            processed_features += 1
            geometry = feature.geometry()
            if geometry.isNull() or geometry.isEmpty():
                continue

            geometry = QgsGeometry(geometry)
            try:
                transform_result = geometry.transform(coordinate_transform)
            except QgsCsException as error:
                raise QgsProcessingException(
                    f"Erro ao reprojetar a geometria da feição {feature.id()}: "
                    f"{error}"
                ) from error
            if transform_result != Qgis.GeometryOperationResult.Success:
                raise QgsProcessingException(
                    f"Não foi possível reprojetar a geometria da feição "
                    f"{feature.id()} para o CRS do raster."
                )

            batch_features.append(feature)
            batch_json.append(
                {
                    "type": "Feature",
                    "geometry": json.loads(geometry.asJson()),
                    "properties": {},
                }
            )

            if len(batch_features) >= self.FEATURE_BATCH_SIZE:
                if not process_batch():
                    return {}

        if not process_batch():
            return {}
        if feedback.isCanceled():
            return {}

        feedback.setProgress(100)
        return {self.OUTPUT: dest_id}