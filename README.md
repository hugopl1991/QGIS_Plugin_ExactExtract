# Exact Extract Zonal

Plugin para QGIS 4.2 que calcula estatísticas zonais rápidas de um raster para cada polígono de uma camada vetorial, usando a biblioteca [`exactextract`](https://github.com/isciences/exactextract).

O `exactextract` considera a fração de cada pixel coberta pelo polígono, o que torna os resultados mais precisos nas bordas das feições do que os métodos que contam apenas os pixels cujo centro cai dentro do polígono.

## Recursos

- Estatísticas zonais de um raster para cada polígono de uma camada vetorial.
- Cálculo em uma ou mais bandas do raster na mesma execução.
- Suporte a raster e vetor em sistemas de referência de coordenadas (CRS) diferentes, com reprojeção automática das geometrias para o CRS do raster.
- Respeita o valor de nodata definido nas propriedades da camada raster.
- Mantém na saída as feições sem geometria.
- Processamento em lotes de 500 feições para limitar o uso de memória.
- Integração com a Caixa de Ferramentas de Processamento e com o `qgis_process`.
- Instalação assistida do `exactextract` pelo menu do plugin.

## Estatísticas suportadas

`mean`, `sum`, `count`, `min`, `max`, `median`, `mode`, `minority`, `variety`, `stdev` e `variance`.

As estatísticas são escolhidas em uma lista no próprio algoritmo. O padrão é `mean`, `count` e `sum`.

## Requisitos

- QGIS 4.2 ou superior.
- `exactextract` 0.3.0 ou superior, instalado no Python do QGIS.

Se o `exactextract` não estiver instalado, o plugin avisa ao abrir o QGIS. A instalação pode ser feita pelo menu **Complementos > Exact Extract > Instalar dependências do Exact Extract**. Quando não há permissão de escrita na pasta do QGIS, a biblioteca é instalada na pasta do usuário, e o plugin a encontra sem precisar reiniciar o QGIS.

## Instalação

### Pela Release (recomendado)

1. Baixe o arquivo `.zip` da versão mais recente na página [Releases](https://github.com/hugopl1991/QGIS_Plugin_ExactExtract/releases).
2. No QGIS, abra **Complementos > Gerenciar e Instalar Complementos**.
3. Selecione **Instalar a partir de ZIP**, escolha o arquivo e confirme.

### Instalação manual

Copie a pasta `exact_extract_plugin` para a pasta de plugins do QGIS e reinicie o aplicativo. A localização dessa pasta varia conforme o sistema operacional e aparece em **Configurações > Perfis de Usuário > Abrir Pasta do Perfil Ativo**, dentro de `python/plugins`.

## Uso

1. Abra a Caixa de Ferramentas de Processamento.
2. Procure por **Estatísticas Zonais (Exact Extract)** no grupo **Análise Raster**.
3. Preencha os parâmetros:
   - **Camada Vetorial de Polígonos:** as áreas onde as estatísticas serão calculadas;
   - **Camada Raster:** o raster com os valores;
   - **Bandas:** uma ou mais bandas do raster (padrão: banda 1);
   - **Estatísticas:** as estatísticas desejadas;
   - **Prefixo dos campos calculados:** opcional, explicado abaixo;
   - **Resultado das Estatísticas:** a camada de saída.
4. Execute o algoritmo.

A camada vetorial e o raster precisam ter um CRS definido.

### Nomes dos campos calculados

Cada estatística vira um campo na camada de saída. Com uma banda, o campo recebe o nome da estatística, por exemplo `mean`. Com mais de uma banda, o número da banda entra no nome, por exemplo `b1_mean` e `b2_mean`.

O prefixo é colocado antes de cada nome. Com o prefixo `bio_`, por exemplo, o campo fica `bio_mean`. Ele é obrigatório quando a camada vetorial já tem campos com os mesmos nomes das estatísticas, porque o plugin não sobrescreve campos existentes.

### Uso pelo qgis_process

O algoritmo pode ser executado fora da interface do QGIS, em scripts e rotinas automatizadas, pelo identificador:

```
exactextract_provider:exactextract_zonal
```

Parâmetros: `INPUT_VECTOR`, `INPUT_RASTER`, `BANDS`, `STATS`, `PREFIX` e `OUTPUT`.

Para ver a descrição completa dos parâmetros:

```
qgis_process help exactextract_provider:exactextract_zonal
```

## Estrutura do repositório

- `exact_extract_plugin/`: código-fonte do plugin.
  - `__init__.py`: ponto de entrada que o QGIS usa para carregar o plugin.
  - `plugin.py`: menu do plugin e aviso de dependência ausente.
  - `provider.py`: registro do algoritmo na Caixa de Ferramentas de Processamento.
  - `algorithm.py`: parâmetros e execução do cálculo zonal.
  - `extraction.py`: ligação entre as camadas do QGIS e o `exactextract`.
  - `dependencies.py`: verificação e instalação do `exactextract`.
  - `metadata.txt`: metadados exibidos pelo QGIS.
  - `icon.svg`: ícone do plugin.
  - `LICENSE`: texto da licença.

## Gerar o pacote

Para gerar o `.zip` a partir do código, remova antes as pastas `__pycache__` e os arquivos `.pyc` e execute, na raiz do repositório:

```
python -m zipfile -c exact_extract_plugin.zip exact_extract_plugin
```

## Histórico de versões

- **1.1.1:** corrige estatísticas nulas em rasters com várias bandas e adiciona a seleção de bandas; respeita o nodata definido nas propriedades da camada; mantém feições sem geometria na saída; disponibiliza o algoritmo no `qgis_process`; adiciona a lista de estatísticas, o prefixo dos campos e as estatísticas `minority` e `variety`; remove a dependência do `pandas` e acelera o processamento; encontra o `exactextract` na pasta do usuário sem reiniciar o QGIS e mostra o erro real quando a biblioteca não carrega.
- **1.0.0:** algoritmo de processamento com cálculo em lotes, reprojeção automática para o CRS do raster e instalação assistida das dependências.

## Problemas e sugestões

Relate erros ou sugira melhorias na aba [Issues](https://github.com/hugopl1991/QGIS_Plugin_ExactExtract/issues).

## Licença

Copyright (C) 2026 Hugo Pereira Lima

Distribuído sob a GNU General Public License v3.0 ou posterior. Consulte o arquivo [LICENSE](exact_extract_plugin/LICENSE).