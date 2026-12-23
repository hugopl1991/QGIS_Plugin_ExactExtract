def classFactory(iface):
    from .plugin import ExactExtractPlugin

    return ExactExtractPlugin(iface)
