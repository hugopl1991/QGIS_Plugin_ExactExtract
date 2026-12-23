# Exact Extract Zonal

Plugin de processamento para QGIS 4.2 que calcula estatísticas zonais
rápidas usando a biblioteca [`exactextract`](https://github.com/isciences/exactextract).

## Recursos

- Estatísticas zonais sobre camadas vetoriais de polígonos.
- Suporte a raster e vetor em diferentes CRS.
- Processamento em lotes para limitar o uso de memória.
- Interface integrada ao QGIS Processing.
- Instalação assistida de `exactextract` e `pandas` pelo menu do plugin.

## Estatísticas suportadas

`mean`, `sum`, `count`, `min`, `max`, `median`, `mode`, `stdev` e `variance`.

As estatísticas devem ser informadas em uma lista separada por vírgulas. O
valor padrão é `mean, count, sum`.

## Requisitos

- QGIS 4.2 ou superior.
- Python usado pelo QGIS.
- `exactextract>=0.3.0`.
- `pandas`.

Ao abrir o plugin pela primeira vez, o QGIS oferece a instalação das
dependências ausentes. Também é possível usar o menu
**Exact Extract > Instalar dependências do Exact Extract**.

## Instalação

### Pelo arquivo ZIP

1. Gere o pacote a partir da raiz deste repositório:

   ```powershell
   python -m zipfile -c exact_extract_plugin.zip exact_extract_plugin
   ```

2. No QGIS, abra **Complementos > Gerenciar e Instalar Complementos**.
3. Selecione **Instalar a partir de ZIP**.
4. Escolha `exact_extract_plugin.zip` e confirme.
5. Reinicie o QGIS, caso o instalador de dependências tenha sido usado.

### Instalação manual

Copie a pasta `exact_extract_plugin` para a pasta de plugins do QGIS e reinicie
o aplicativo. A localização da pasta varia conforme o sistema operacional.

## Uso

1. Abra a Caixa de Ferramentas de Processamento.
2. Procure por **Estatísticas Zonais (Exact Extract)** no grupo
   **Análise Raster**.
3. Selecione:
   - a camada vetorial de polígonos;
   - a camada raster;
   - as estatísticas desejadas;
   - a saída vetorial.
4. Execute o algoritmo.

O plugin reprojeta automaticamente as geometrias para o CRS do raster. A
camada vetorial e o raster precisam ter CRS válidos. Os nomes dos campos
calculados não podem coincidir com campos já existentes na camada vetorial.

## Estrutura do repositório

- `exact_extract_plugin/` — código-fonte do plugin QGIS.
  - `__init__.py` — registro do plugin e instalação das dependências.
  - `provider.py` — provedor do algoritmo Processing.
  - `algorithm.py` — implementação do cálculo zonal.
  - `metadata.txt` — metadados exibidos pelo QGIS.
- `exact_extract_zonal.py` — implementação anterior, mantida como referência.
- `exact_extract_plugin.zip` — pacote distribuível do plugin.

## Desenvolvimento

Execute o QGIS com o diretório do plugin disponível na pasta de complementos
para testar alterações. Antes de gerar um novo pacote, remova arquivos
`__pycache__` e `.pyc` para evitar que artefatos locais sejam incluídos.

## Licença

Copyright (C) 2026 Hugo Pereira Lima

Distribuído sob a GNU General Public License v3.0 ou posterior. Consulte o
arquivo [LICENSE](exact_extract_plugin/LICENSE).
