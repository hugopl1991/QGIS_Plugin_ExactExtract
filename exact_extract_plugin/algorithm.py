import os

from qgis.PyQt.QtCore import QCoreApplication, QMetaType
from qgis.PyQt.QtGui import QIcon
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
    QgsProcessingParameterBand,
    QgsProcessingParameterEnum,
    QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFeatureSource,
    QgsProcessingParameterRasterLayer,
    QgsProcessingParameterString,
    QgsProviderRegistry,
    QgsRasterRange,
    QgsWkbTypes,
)


class ExactExtractAlgorithm(QgsProcessingAlgorithm):
    INPUT_VECTOR = "INPUT_VECTOR"
    INPUT_RASTER = "INPUT_RASTER"
    BANDS = "BANDS"
    STATS = "STATS"
    PREFIX = "PREFIX"
    OUTPUT = "OUTPUT"
    FEATURE_BATCH_SIZE = 500
    DEFAULT_STATS = ["mean", "count", "sum"]
    SUPPORTED_STATS = [
        "mean",
        "sum",
        "count",
        "min",
        "max",
        "median",
        "mode",
        "minority",
        "variety",
        "stdev",
        "variance",
    ]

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

    def icon(self):
        return QIcon(os.path.join(os.path.dirname(__file__), "icon.svg"))

    def tags(self):
        return ["zonal", "statistics", "estatística", "raster", "exactextract"]

    def shortHelpString(self):
        return self.tr(
            "Calcula estatísticas zonais com exactextract, que pondera cada "
            "pixel pela fração coberta pelo polígono.\n\n"
            "Bandas: uma ou mais bandas do raster. Com uma banda, o campo recebe "
            "o nome da estatística (mean). Com várias, recebe também o número da "
            "banda (b1_mean, b2_mean).\n\n"
            "Prefixo: texto opcional no início do nome dos campos calculados. "
            "Use-o quando a camada já tiver campos com os mesmos nomes.\n\n"
            "O campo count é a soma das frações de pixel cobertas, por isso pode "
            "ter casas decimais.\n\n"
            "O campo median usa a mediana ponderada do exactextract, que interpola "
            "entre valores distintos. Em rasters com muitos valores repetidos "
            "(classes, contagens), ela pode diferir bastante da mediana comum.\n\n"
            "Os valores nodata do arquivo e os definidos nas "
            "propriedades da camada são ignorados.\n\n"
            "Vetor e raster podem estar em CRS diferentes: as geometrias são "
            "reprojetadas para o CRS do raster. Feições sem geometria são "
            "mantidas na saída com estatísticas nulas."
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
            QgsProcessingParameterBand(
                self.BANDS,
                self.tr("Bandas"),
                defaultValue=[1],
                parentLayerParameterName=self.INPUT_RASTER,
                allowMultiple=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterEnum(
                self.STATS,
                self.tr("Estatísticas"),
                options=self.SUPPORTED_STATS,
                allowMultiple=True,
                defaultValue=self.DEFAULT_STATS,
                usesStaticStrings=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterString(
                self.PREFIX,
                self.tr("Prefixo dos campos calculados"),
                optional=True,
            )
        )
        self.addParameter(
            QgsProcessingParameterFeatureSink(
                self.OUTPUT,
                self.tr("Resultado das Estatísticas"),
                Qgis.ProcessingSourceType.VectorPolygon,
            )
        )

    def _stats(self, parameters, context):
        """Lê as estatísticas, aceitando também o texto usado até a versão 1.0.0."""
        value = parameters.get(self.STATS)
        if value is None:
            return list(self.DEFAULT_STATS)
        if isinstance(value, str):
            value = value.split(",")
        elif not isinstance(value, (list, tuple)):
            value = self.parameterAsEnumStrings(parameters, self.STATS, context)

        stats = [str(stat).strip().lower() for stat in value if str(stat).strip()]
        if not stats:
            raise QgsProcessingException("Informe pelo menos uma estatística.")

        unsupported = sorted(set(stats) - set(self.SUPPORTED_STATS))
        if unsupported:
            raise QgsProcessingException(
                "Estatísticas não suportadas: "
                + ", ".join(unsupported)
                + ". Opções: "
                + ", ".join(self.SUPPORTED_STATS)
                + "."
            )
        if len(stats) != len(set(stats)):
            raise QgsProcessingException("A lista contém estatísticas repetidas.")
        return stats

    def checkParameterValues(self, parameters, context):
        try:
            stats = self._stats(parameters, context)
        except QgsProcessingException as error:
            return False, str(error)
        return super().checkParameterValues(
            {**parameters, self.STATS: stats}, context
        )

    def prepareAlgorithm(self, parameters, context, feedback):
        # A camada pertence à thread principal; tudo que depende dela é lido
        # aqui, antes de o cálculo seguir para segundo plano.
        layer = self.parameterAsRasterLayer(parameters, self.INPUT_RASTER, context)
        if layer is None:
            raise QgsProcessingException(
                self.invalidRasterError(parameters, self.INPUT_RASTER)
            )
        if layer.providerType() != "gdal":
            raise QgsProcessingException(
                "O raster precisa ser um arquivo lido pelo GDAL. Camadas do tipo "
                f"'{layer.providerType()}' não são suportadas: exporte a camada "
                "para GeoTIFF e use o arquivo gerado."
            )

        self._raster_path = layer.source().split("|")[0]
        self._open_options = (
            QgsProviderRegistry.instance()
            .decodeUri("gdal", layer.source())
            .get("openOptions")
            or []
        )
        self._raster_crs = layer.crs()
        self._raster_extent = layer.extent()

        bands = list(
            dict.fromkeys(self.parameterAsInts(parameters, self.BANDS, context))
        ) or [1]
        invalid = [b for b in bands if not 1 <= b <= layer.bandCount()]
        if invalid:
            raise QgsProcessingException(
                "Banda(s) inexistente(s) no raster: "
                + ", ".join(map(str, invalid))
                + f". O raster tem {layer.bandCount()} banda(s)."
            )

        provider = layer.dataProvider()
        self._bands = [
            (
                band,
                provider.useSourceNoDataValue(band),
                [
                    self._range_limits(item)
                    for item in provider.userNoDataValues(band)
                ],
            )
            for band in bands
        ]
        return True

    @staticmethod
    def _range_limits(item):
        bounds = item.bounds()
        both = QgsRasterRange.BoundsType.IncludeMinAndMax
        return (
            item.min(),
            item.max(),
            bounds in (both, QgsRasterRange.BoundsType.IncludeMin),
            bounds in (both, QgsRasterRange.BoundsType.IncludeMax),
        )

    @staticmethod
    def _to_raster_wkb(feature, coordinate_transform):
        """Devolve o WKB e o retângulo envolvente no CRS do raster."""
        geometry = QgsGeometry(feature.geometry())
        if QgsWkbTypes.isCurvedType(geometry.wkbType()):
            geometry = QgsGeometry(geometry.constGet().segmentize())
        # Z e M não participam do cálculo.
        geometry.get().dropZValue()
        geometry.get().dropMValue()

        try:
            result = geometry.transform(coordinate_transform)
        except QgsCsException as error:
            raise QgsProcessingException(
                f"Erro ao reprojetar a geometria da feição {feature.id()}: {error}"
            ) from error
        if result != Qgis.GeometryOperationResult.Success:
            raise QgsProcessingException(
                "Não foi possível reprojetar a geometria da feição "
                f"{feature.id()} para o CRS do raster."
            )
        return bytes(geometry.asWkb()), geometry.boundingBox()

    def processAlgorithm(self, parameters, context, feedback):
        try:
            from . import extraction
        except (ImportError, OSError) as error:
            raise QgsProcessingException(
                "Não foi possível carregar o exactextract. Instale "
                "exactextract>=0.3.0 no Python do QGIS pelo menu 'Exact Extract > "
                f"Instalar dependências do Exact Extract'. Detalhe: {error}"
            ) from error

        source = self.parameterAsSource(parameters, self.INPUT_VECTOR, context)
        if source is None:
            raise QgsProcessingException(
                self.invalidSourceError(parameters, self.INPUT_VECTOR)
            )
        stats = self._stats(parameters, context)
        prefix = self.parameterAsString(parameters, self.PREFIX, context).strip()

        source_crs = source.sourceCrs()
        if not source_crs.isValid() or not self._raster_crs.isValid():
            raise QgsProcessingException(
                "A camada vetorial e o raster precisam ter um CRS definido."
            )

        multiple_bands = len(self._bands) > 1
        stat_names = [
            prefix + (f"b{band}_" if multiple_bands else "") + stat
            for band, _, _ in self._bands
            for stat in stats
        ]
        output_fields = QgsFields(source.fields())
        existing_names = {field.name().casefold() for field in output_fields}
        collisions = [n for n in stat_names if n.casefold() in existing_names]
        if collisions:
            raise QgsProcessingException(
                "A camada já contém campo(s) com estes nomes: "
                + ", ".join(collisions)
                + ". Informe um prefixo para os campos calculados."
            )
        for name in stat_names:
            output_fields.append(QgsField(name, QMetaType.Type.Double))

        try:
            dataset = extraction.open_raster(self._raster_path, self._open_options)
            bands = [
                extraction.BandSource(dataset, *settings) for settings in self._bands
            ]
        except ValueError as error:
            raise QgsProcessingException(str(error)) from error

        coordinate_transform = QgsCoordinateTransform(
            source_crs, self._raster_crs, context.transformContext()
        )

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

        total = source.featureCount()
        empty_values = [None] * len(stat_names)
        done = without_geometry = outside = 0
        batch = []  # pares (feição, WKB); WKB é None quando não há geometria

        def report_progress(fraction, _message=None):
            if feedback.isCanceled():
                raise RuntimeError("Processamento cancelado.")
            if total > 0:
                current = done + len(batch) * fraction
                feedback.setProgress(min(100.0, current * 100.0 / total))

        def process_batch():
            nonlocal done
            wkbs = [wkb for _, wkb in batch if wkb is not None]
            try:
                results = (
                    extraction.zonal_stats(bands, wkbs, stats, report_progress)
                    if wkbs
                    else []
                )
            except Exception as error:
                if feedback.isCanceled():
                    return False
                raise QgsProcessingException(
                    f"Erro no exactextract: {error}"
                ) from error
            if len(results) != len(wkbs):
                raise QgsProcessingException(
                    "O exactextract retornou uma quantidade inesperada de resultados."
                )

            values = iter(results)
            for feature, wkb in batch:
                output = QgsFeature(output_fields)
                output.setGeometry(feature.geometry())
                output.setAttributes(
                    feature.attributes()
                    + (empty_values if wkb is None else next(values))
                )
                if not sink.addFeature(output, QgsFeatureSink.Flag.FastInsert):
                    raise QgsProcessingException(
                        self.writeFeatureError(sink, parameters, self.OUTPUT)
                    )
            done += len(batch)
            batch.clear()
            return not feedback.isCanceled()

        for feature in source.getFeatures():
            if feedback.isCanceled():
                return {}

            wkb = None
            if feature.hasGeometry() and not feature.geometry().isEmpty():
                wkb, box = self._to_raster_wkb(feature, coordinate_transform)
                if not box.intersects(self._raster_extent):
                    outside += 1
            else:
                without_geometry += 1
            batch.append((feature, wkb))

            if len(batch) >= self.FEATURE_BATCH_SIZE and not process_batch():
                return {}

        if batch and not process_batch():
            return {}

        feedback.pushInfo(f"{done} feições processadas.")
        if "median" in stats:
            feedback.pushWarning(
                "median é uma mediana ponderada e interpolada: em rasters com "
                "muitos valores repetidos, pode diferir bastante da mediana comum."
            )
        if without_geometry:
            feedback.pushWarning(
                f"{without_geometry} feição(ões) sem geometria: mantidas na saída "
                "com estatísticas nulas."
            )
        if outside:
            feedback.pushWarning(
                f"{outside} feição(ões) totalmente fora do raster. Se não era "
                "esperado, confira o CRS das duas camadas."
            )
        feedback.setProgress(100)
        return {self.OUTPUT: dest_id}
