# fingerprint-lab

[![CI](https://github.com/Pauloh7/fingerprint-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/Pauloh7/fingerprint-lab/actions/workflows/ci.yml)

*[Read in English](README.md)*

O Chrome sem janela do Selenium diz `HeadlessChrome` no User-Agent. Troque só esse texto e a palavra some, mas o Chrome
deixa de mandar três cabeçalhos que o real sempre mandou. **A correção cria uma diferença nova.**

Este laboratório encontra esse tipo de coisa. Ele mede o que um cliente de scraping revela em cinco camadas e compara com
um navegador aberto à mão.

**[Ver os resultados](https://pauloh7.github.io/fingerprint-lab/pt.html)**

[<picture><source media="(prefers-color-scheme: dark)" srcset="docs/layers-dark.svg"><img src="docs/layers-light.svg" alt="Nove ferramentas e as camadas em que cada uma difere de um navegador real. O Selenium com só o User-Agent corrigido deixa de diferir no User-Agent, mas passa a diferir nos cabeçalhos."></picture>](https://pauloh7.github.io/fingerprint-lab/pt.html)

*Nove dos 23 clientes, medidos três vezes em 26/12/2026 contra o Chrome 159 e o Firefox 162.*

## O que ele achou

- **O curl_cffi bate com os navegadores em TLS e HTTP/2.** Como Chrome, o que o entregou estava acima disso: um cabeçalho
  `cache-control` a mais e um User-Agent que diz macOS em uma máquina Windows.
- **O navegador que vem com a ferramenta não é o que as pessoas usam.** Os do Playwright e do Puppeteer já diferem do
  Chrome e do Firefox instalados no TLS. Abrir o Chrome instalado resolve.
- **O JavaScript entrega a maior parte da automação.** Playwright, Selenium e Puppeteer tinham `navigator.webdriver` true.
  nodriver, SeleniumBase e Camoufox, não.
- **Dá para corrigir tudo, menos uma coisa.** Com todas as correções, a única diferença que sobrou no Selenium, no
  Playwright e no Puppeteer foi uma janela de tamanho 0×0 quando a página carrega. A causa ainda não é conhecida.

[Todos os achados](docs/findings.pt-BR.md) · [Tabela com cada fingerprint, em inglês](results/RESULTS.md)

## Como ele mede

1. Um servidor HTTPS local lê os primeiros bytes de cada conexão, antes do handshake TLS, e depois os frames e cabeçalhos HTTP/2.
2. A página que ele serve roda um script que informa o que o JavaScript vê.
3. Cada cliente é comparado com o navegador real da família dele, aberto à mão na mesma rodada.
4. Tudo roda três vezes. A diferença que aparece só em parte das rodadas é marcada assim.

Para conferir o próprio servidor, cinco clientes também vão ao [tls.peet.ws](https://tls.peet.ws), um serviço independente.
Em 26/12/2026 os cinco tiveram [os mesmos fingerprints JA4 e HTTP/2](results/validation/peet_comparison.json) nos dois.

## Como rodar

```bash
pip install -e ".[clients,dev]"
python clients/run_clients.py --only requests curl_cffi-chrome chrome-real
python scripts/report.py
```

Para todos os clientes faltam algumas instalações: veja [como funciona](docs/how-it-works.pt-BR.md#como-rodar).

## Limites

- **"Nenhuma diferença" não quer dizer indetectável.** Quer dizer que estas verificações não acharam nenhuma. Nenhum produto anti-bot foi testado.
- Uma máquina Windows. Outras versões, sistemas e placas de vídeo podem mudar os resultados.
- HTTP/3, TCP, canvas, áudio e movimento do mouse não são medidos.
- Tudo roda em `localhost`. Nada aqui mira ou contorna um site de terceiros.

O [sensor-readout](https://github.com/Pauloh7/sensor-readout) olha o outro lado: o que um script de detecção de bots lê.

## Licença

[MIT](LICENSE)
