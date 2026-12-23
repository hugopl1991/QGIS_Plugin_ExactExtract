"""Adaptadores entre os objetos do QGIS e a biblioteca exactextract.

Este módulo importa exactextract e, por isso, só deve ser importado durante a
execução do algoritmo. Assim o plugin carrega mesmo sem a dependência.
"""

import math

import numpy as np
from exactextract import exact_extract
from exactextract.feature import FeatureSource, JSONFeature
from exactextract.raster import GDALRasterSource
from osgeo import gdal


class ZoneFeature(JSONFeature):
    """Zona cuja geometria é entregue em WKB, sem conversão para GeoJSON."""

    def __init__(self, wkb):
        super().__init__()
        self._wkb = wkb

    def geometry(self):
        return self._wkb


class ZoneSource(FeatureSource):
    def __init__(self, wkbs):
        super().__init__()
        self._wkbs = wkbs

    def count(self):
        return len(self._wkbs)

    def __iter__(self):
        for wkb in self._wkbs:
            yield ZoneFeature(wkb)

    def srs_wkt(self):
        # As geometrias já chegam no CRS do raster.
        return None


class BandSource(GDALRasterSource):
    """Banda GDAL que respeita a configuração de nodata feita no QGIS."""

    def __init__(self, dataset, band, use_source_nodata=True, nodata_ranges=()):
        # exactextract chama nodata_value() durante a leitura; os atributos
        # precisam existir antes da inicialização da classe base.
        self._use_source_nodata = use_source_nodata
        self._nodata_ranges = tuple(nodata_ranges)
        super().__init__(dataset, band, name=f"b{band}")
        if not use_source_nodata and (
            self.band.GetMaskFlags() == gdal.GMF_NODATA
        ):
            self.use_mask_band = False

    def nodata_value(self):
        return super().nodata_value() if self._use_source_nodata else None

    def read_window(self, x0, y0, nx, ny):
        data = super().read_window(x0, y0, nx, ny)
        if not self._nodata_ranges:
            return data

        values = np.ma.getdata(data)
        mask = np.ma.getmaskarray(data).copy()
        for low, high, include_low, include_high in self._nodata_ranges:
            inside = np.ones(values.shape, dtype=bool)
            if not math.isnan(low):
                inside &= values >= low if include_low else values > low
            if not math.isnan(high):
                inside &= values <= high if include_high else values < high
            mask |= inside
        return np.ma.masked_array(values, mask)


def open_raster(path, open_options=()):
    """Abre o raster e recusa grades que o exactextract leria errado."""
    try:
        dataset = gdal.OpenEx(
            path, gdal.OF_RASTER, open_options=list(open_options)
        )
    except RuntimeError as error:
        raise ValueError(f"O GDAL não conseguiu abrir o raster: {error}") from error
    if dataset is None:
        raise ValueError(
            f"O GDAL não conseguiu abrir o raster: {gdal.GetLastErrorMsg()}"
        )

    transform = dataset.GetGeoTransform()
    if transform[2] != 0 or transform[4] != 0:
        raise ValueError(
            "O raster é rotacionado. Reprojete-o (gdalwarp) antes de calcular."
        )
    if transform[1] < 0 or transform[5] > 0:
        # O exactextract supõe a origem no canto superior esquerdo e, sem este
        # aviso, devolveria valores de outra posição.
        raise ValueError(
            "O raster está armazenado com linhas ou colunas invertidas. "
            "Reprojete-o (gdalwarp) antes de calcular."
        )
    return dataset


def zonal_stats(bands, wkbs, stats, progress):
    """Retorna, para cada zona, os valores ordenados por banda e estatística."""
    results = exact_extract(bands, ZoneSource(wkbs), stats, progress=progress)
    names = [
        f"{band.name()}_{stat}" if len(bands) > 1 else stat
        for band in bands
        for stat in stats
    ]
    # O acesso direto pela chave é intencional: um nome inesperado deve gerar
    # erro, e não uma coluna vazia.
    return [
        [_number(result["properties"][name]) for name in names]
        for result in results
    ]


def _number(value):
    if value is None or value is np.ma.masked:
        return None
    value = float(value)
    return None if math.isnan(value) else value
