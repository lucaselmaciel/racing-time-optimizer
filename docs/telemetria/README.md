# Validação com telemetria real

O modelo foi comparado com as voltas da pole de 2025 em 11 pistas, usando o veículo "Fórmula (alto grip)" no
traçado otimizado. Conclusões de 27/12/2026; os números completos estão em [resultados.md](resultados.md).

## Conclusões

1. **O modelo é 5,2% mais lento que a pole, em média**, sempre para o mesmo lado: de 1,4% em Sakhir a 8,1% em Spielberg.
2. **O principal motivo é o grip em curva, que cresce pouco com a velocidade.** Nas curvas lentas o modelo perde 3%
   de velocidade; acima de 200 km/h, perde 19%.
3. **Corrigir só o grip em curva reduz o erro médio para 2,3%.** Em cada pista, o grip foi ajustado apenas com as
   curvas das outras 10, então o número vale para uma pista que o ajuste nunca viu.
4. **Potência e arrasto estão bons.** Entre 180 e 300 km/h, a aceleração do modelo fica a até 0,6 m/s² da real sem
   DRS. O DRS, que o modelo não tem, acrescenta de 0,7 a 1,9 m/s² e explica parte da velocidade máxima menor.
5. **A freada em alta velocidade é otimista:** 74 m/s² no modelo contra 46 m/s² na pista, acima de 300 km/h. Isso
   compensa uma pequena parte do erro de grip.

![Velocidade mínima em cada curva, real e modelo](curvas.svg)

## Como a comparação é feita

- A telemetria vem da [OpenF1](https://openf1.org), uma API pública, não oficial e sem login, com cerca de 4 amostras
  por segundo. Os dados ficam em `data/telemetry/`, fora do Git.
- A volta real está em outro sistema de coordenadas. Ela é girada e deslocada até cair sobre a pista do projeto, e a
  velocidade é lida na mesma posição da linha central usada pelo modelo.
- Se a volta real passa mais de 6 m da borda do mapa em algum ponto, a pista sai da comparação. Isso separa sozinho
  os circuitos que mudaram de traçado (Barcelona, Melbourne e Yas Marina) e os que diferem do mapa em algum trecho
  (Shanghai e Zandvoort). Nas pistas aceitas, o máximo é de uns 4 m, dentro do erro de posição.

## Limites

- O modelo supõe pista plana. Subidas e inclinação lateral não entram, e Spa, por exemplo, tem cerca de 100 m de
  desnível. O efeito disso no tempo não foi medido.
- O grip real varia com o asfalto, a temperatura e o pneu. Uma única "Fórmula" não vai acertar todas as pistas: com o
  grip corrigido, os erros ainda vão de −4,7% a +1,8%.
- O grip real é estimado supondo que o piloto usa o mesmo raio de curva do modelo.
- São 11 voltas, uma por pista e de uma só temporada.

## Como refazer

```powershell
.\.venv\Scripts\python -m validation.report
```

Na primeira vez, o download leva cerca de 3 minutos, por causa do limite de 30 pedidos por minuto da OpenF1. Depois, o
relatório leva cerca de 20 segundos.
