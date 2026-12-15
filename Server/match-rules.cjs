// Regras de client/src/game/sim/modos.ts do DoutoresGame.
const vec = (x = 0, y = 0, z = 0) => ({ x, y, z });
const copy = point => ({ ...point });

// Modos de jogo inspirados no Overwatch 2 (simulação pura: sem Three.js, DOM nem rede).
// 1) Escolta (Carga com 3 checkpoints)
// 2) Zona de Conflito (Controle melhor de 3 rodadas)
// 3) Treino (modo livre original)

/** Regras oficiais do modo Escolta (Payload — Overwatch 2). */
const REGRAS_ESCOLTA = {
  /** Tempo inicial para alcançar o Checkpoint 1 (4:00). */
  tempoInicial: 240,
  /** Tempo adicionado ao alcançar cada checkpoint: CP1 (+3:00), CP2 (+2:30), CP3 (vitória). */
  bonusCheckpoint: [180, 150, 0],
  /** Quantidade de checkpoints até o destino final. */
  checkpoints: 3,
  /** Raio de proximidade da carga para empurrar, contestar e curar (m). */
  raio: 6,
  /** Altura máxima acima da carga que ainda conta como presença (m). */
  alturaRaio: 4,
  /** Dimensões sólidas do carro da carga (m) para cobertura real em altura e largura. */
  dimensoesCarga: { comprimento: 4.8, largura: 2.8, altura: 2.55 },
  /** Velocidade base com 1 atacante (m/s). */
  velocidadeBase: 1.7,
  /** Escala de velocidade para 0, 1, 2 e 3+ atacantes (máximo +33%). */
  multiplicadores: [0, 1, 1.165, 1.33],
  /** Segundos sem atacantes no raio até a carga começar a recuar. */
  esperaRecuo: 10,
  /** Velocidade de recuo até o último checkpoint capturado (m/s). */
  velocidadeRecuo: 0.3,
  /** Cura passiva para atacantes próximos à carga (HP/s). */
  curaPorSegundo: 5,
  /** Janela de toque antes de 0:00 que aciona Prorrogação (s). */
  janelaProrrogacao: 3,
  /** Tempo inicial do pavio da Prorrogação sem atacantes no objetivo (s). */
  pavioInicial: 4,
  /** Tempo mínimo do pavio após Prorrogação prolongada (s). */
  pavioMinimo: 0.8,
  /** Tempo acumulado em Prorrogação após o qual o pavio acelera (s). */
  inicioAceleracaoProrrogacao: 20,
  /** Segundos extras adicionados ao renascimento durante Prorrogação. */
  penalidadeRenascerProrrogacao: 3,
};

/** Regras oficiais do modo Zona de Conflito (Control — Overwatch 2). */
const REGRAS_CONTROLE = {
  /** Melhor de 3 rodadas (primeiro time a 2 vitórias vence). */
  rodadasParaVencer: 2,
  /** Tempo de ponto bloqueado no início de cada rodada (s). */
  tempoDesbloqueio: 30,
  /** Tempo base para capturar com 1 jogador sem inimigos (s). */
  tempoCapturaBase: 7,
  /** Escala de captura para 0, 1, 2 e 3+ jogadores (máximo +33%). */
  multiplicadores: [0, 1, 1.165, 1.33],
  /** Decaimento do progresso de captura ao sair do ponto sem concluir (fração/s). */
  decaimentoCaptura: 0.1,
  /** Avanço de posse: 100% em 120 s (1% a cada 1,2 s). */
  taxaProgresso: 100 / 120,
  /** Raio padrão da zona de disputa (m). */
  raioPadrao: 6,
  /** Altura máxima acima do chão para contar presença na zona (m). */
  alturaRaio: 3.5,
  /** Janela de toque antes de 99%→100% que aciona Prorrogação (s). */
  janelaProrrogacao: 3,
  pavioInicial: 4,
  pavioMinimo: 0.8,
  inicioAceleracaoProrrogacao: 20,
  penalidadeRenascerProrrogacao: 3,
  /** Pausa entre o fim de uma rodada e o início da próxima (s). */
  intervaloEntreRodadas: 4,
};

/** Duração do pavio de prorrogação conforme o tempo acumulado (acelera após 20 s, igual ao OW2). */
function duracaoPavioProrrogacao(tempoEmProrrogacao, inicial = 4, minimo = 0.8, inicioAceleracao = 20) {
  if (tempoEmProrrogacao <= inicioAceleracao) return inicial;
  const k = Math.min(1, (tempoEmProrrogacao - inicioAceleracao) / 40);
  return inicial + (minimo - inicial) * k;
}

function rotaPadrao(mapa) {
  if (mapa.rotaCarga && mapa.rotaCarga.pontos.length >= 4) {
    return mapa.rotaCarga.pontos.map(copy);
  }
  const inicio = Math.max(-mapa.limite + 22, -38);
  const fim = Math.min(mapa.limite - 20, 40);
  const passo = (fim - inicio) / 3;
  return [
    vec(inicio, 0, 0),
    vec(inicio + passo, 0, 0),
    vec(inicio + passo * 2, 0, 0),
    vec(fim, 0, 0),
  ];
}

function distanciasDaRota(pontos) {
  const dists = [0];
  let total = 0;
  for (let i = 1; i < pontos.length; i++) {
    const a = pontos[i - 1] ;
    const b = pontos[i] ;
    total += Math.hypot(b.x - a.x, b.y - a.y, b.z - a.z);
    dists.push(total);
  }
  return dists;
}

function pontoNaRota(pontos, dists, distancia) {
  const total = dists[dists.length - 1] ?? 0;
  const d = Math.max(0, Math.min(total, distancia));
  for (let i = 1; i < pontos.length; i++) {
    const d0 = dists[i - 1];
    const d1 = dists[i];
    if (d <= d1 || i === pontos.length - 1) {
      const a = pontos[i - 1];
      const b = pontos[i];
      const seg = Math.max(1e-6, d1 - d0);
      const t = Math.max(0, Math.min(1, (d - d0) / seg));
      return { x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t, z: a.z + (b.z - a.z) * t };
    }
  }
  return copy(pontos[0] ?? vec());
}

function amostrarRota(pontos, distancia) {
  const dists = distanciasDaRota(pontos);
  const total = dists[dists.length - 1] ?? 0;
  const d = Math.max(0, Math.min(total, distancia));
  const posicao = pontoNaRota(pontos, dists, d);
  const meiaBase = Math.min(2.0, total * 0.15);
  const tras = pontoNaRota(pontos, dists, d - meiaBase);
  const frente = pontoNaRota(pontos, dists, d + meiaBase);
  const dx = frente.x - tras.x;
  const dy = frente.y - tras.y;
  const dz = frente.z - tras.z;
  const len = Math.hypot(dx, dy, dz) || 1;
  return {
    posicao,
    direcao: { x: dx / len, y: dy / len, z: dz / len },
  };
}

function criarEstadoModo(modo, mapa) {
  if (modo === 'treino') return { tipo: 'treino' };
  if (modo === 'escolta') {
    const pontosRota = rotaPadrao(mapa);
    const dists = distanciasDaRota(pontosRota);
    const total = dists[dists.length - 1] ?? 78;
    const fracoes = mapa.rotaCarga?.checkpoints ?? [1 / 3, 2 / 3, 1];
    const distanciasCheckpoints = [
      total * (fracoes[0] ?? 1 / 3),
      total * (fracoes[1] ?? 2 / 3),
      total * (fracoes[2] ?? 1),
    ];
    const posicoesCheckpoints = [
      amostrarRota(pontosRota, distanciasCheckpoints[0]).posicao,
      amostrarRota(pontosRota, distanciasCheckpoints[1]).posicao,
      amostrarRota(pontosRota, distanciasCheckpoints[2]).posicao,
    ];
    const inicio = amostrarRota(pontosRota, 0);
    return {
      tipo: 'escolta',
      pontosRota,
      distanciasCheckpoints,
      posicoesCheckpoints,
      comprimentoTotal: total,
      distancia: 0,
      distanciaMaxima: 0,
      posicao: copy(inicio.posicao),
      posicaoAnterior: copy(inicio.posicao),
      direcao: copy(inicio.direcao),
      checkpointsCapturados: 0,
      tempoRestante: REGRAS_ESCOLTA.tempoInicial,
      estadoCarga: 'parada',
      nivelVelocidade: 0,
      atacantesNoRaio: 0,
      defensoresNoRaio: 0,
      contestado: false,
      semAtacanteDesde: null,
      ultimoToqueAtaque: -Infinity,
      prorrogacao: false,
      pavioProrrogacao: 1,
      tempoEmProrrogacao: 0,
      vencedor: null,
      motivoFim: '',
    };
  }
  const centro = vec(mapa.pontoCentral.x, mapa.pontoCentral.y ?? 0, mapa.pontoCentral.z);
  const raio = Math.max(mapa.pontoCentral.raio, REGRAS_CONTROLE.raioPadrao);
  return {
    tipo: 'controle',
    centro,
    raio,
    rodada: 1,
    rodadas: [0, 0],
    progresso: [0, 0],
    dono: null,
    capturandoTime: null,
    progressoCaptura: 0,
    desbloqueioRestante: REGRAS_CONTROLE.tempoDesbloqueio,
    jogadoresNoPonto: [0, 0],
    contestado: false,
    ultimoToque: [-Infinity, -Infinity],
    prorrogacao: false,
    pavioProrrogacao: 1,
    tempoEmProrrogacao: 0,
    intervaloRodada: 0,
    vencedorRodadaAnterior: null,
    vencedor: null,
    motivoFim: '',
  };
}

function atualizarModo(
  estado,
  atores,
  tempo,
  dt,
) {
  if (estado.tipo === 'treino') return { eventos: [], curarDaCarga: [], reiniciarRodada: false };
  if (estado.tipo === 'escolta') return atualizarEscolta(estado, atores, tempo, dt);
  return atualizarControle(estado, atores, tempo, dt);
}

function noRaioHorizontal(pos, centro, raio, alturaMax) {
  if (Math.abs(pos.y - centro.y) > alturaMax) return false;
  return Math.hypot(pos.x - centro.x, pos.z - centro.z) <= raio;
}

function atualizarEscolta(
  e,
  atores,
  tempo,
  dt,
) {
  const eventos = [];
  const curarDaCarga = [];
  e.posicaoAnterior = copy(e.posicao);
  if (e.vencedor !== null) return { eventos, curarDaCarga, reiniciarRodada: false };

  let atacantes = 0;
  let defensores = 0;
  for (const ator of atores) {
    if (!ator.alive) continue;
    if (!noRaioHorizontal(ator.pos, e.posicao, REGRAS_ESCOLTA.raio, REGRAS_ESCOLTA.alturaRaio)) continue;
    if (ator.team === 0) {
      atacantes++;
      curarDaCarga.push(ator.id);
    } else {
      defensores++;
    }
  }
  e.atacantesNoRaio = atacantes;
  e.defensoresNoRaio = defensores;
  e.contestado = atacantes > 0 && defensores > 0;

  if (atacantes > 0) {
    e.ultimoToqueAtaque = tempo;
    e.semAtacanteDesde = null;
  } else if (e.semAtacanteDesde === null) {
    e.semAtacanteDesde = tempo;
  }

  const minimoRecuo = e.checkpointsCapturados > 0 ? e.distanciasCheckpoints[e.checkpointsCapturados - 1]  : 0;
  if (atacantes > 0 && defensores === 0) {
    const nivel = Math.min(3, atacantes);
    e.nivelVelocidade = nivel;
    e.estadoCarga = 'avancando';
    const velocidade = REGRAS_ESCOLTA.velocidadeBase * REGRAS_ESCOLTA.multiplicadores[nivel];
    e.distancia = Math.min(e.comprimentoTotal, e.distancia + velocidade * dt);
    if (e.distancia > e.distanciaMaxima) e.distanciaMaxima = e.distancia;
  } else if (e.contestado) {
    e.nivelVelocidade = 0;
    e.estadoCarga = 'contestado';
  } else if (
    e.semAtacanteDesde !== null
    && tempo - e.semAtacanteDesde >= REGRAS_ESCOLTA.esperaRecuo
    && e.distancia > minimoRecuo + 1e-6
  ) {
    e.nivelVelocidade = 0;
    e.estadoCarga = 'recuando';
    e.distancia = Math.max(minimoRecuo, e.distancia - REGRAS_ESCOLTA.velocidadeRecuo * dt);
  } else {
    e.nivelVelocidade = 0;
    e.estadoCarga = 'parada';
  }

  const amostra = amostrarRota(e.pontosRota, e.distancia);
  e.posicao = amostra.posicao;
  e.direcao = amostra.direcao;

  // Confere se alcançou um novo checkpoint (1, 2 ou 3).
  while (e.checkpointsCapturados < REGRAS_ESCOLTA.checkpoints) {
    const alvo = e.distanciasCheckpoints[e.checkpointsCapturados] ;
    if (e.distancia + 1e-4 < alvo) break;
    e.checkpointsCapturados++;
    const numero = e.checkpointsCapturados;
    const bonus = REGRAS_ESCOLTA.bonusCheckpoint[numero - 1] ?? 0;
    if (bonus > 0) e.tempoRestante += bonus;
    if (e.prorrogacao) {
      e.prorrogacao = false;
      e.pavioProrrogacao = 1;
      e.tempoEmProrrogacao = 0;
      eventos.push({ type: 'prorrogacao', ativa: false });
    }
    eventos.push({ type: 'checkpoint', numero, tempoAdicionado: bonus });
    if (numero >= REGRAS_ESCOLTA.checkpoints) {
      e.vencedor = 0;
      e.motivoFim = 'A carga chegou ao destino final (3/3 checkpoints)!';
      eventos.push({ type: 'fimPartida', vencedor: 0, motivo: e.motivoFim });
      return { eventos, curarDaCarga, reiniciarRodada: false };
    }
  }

  // Relógio e Prorrogação.
  if (!e.prorrogacao) {
    e.tempoRestante = Math.max(0, e.tempoRestante - dt);
    if (e.tempoRestante <= 0) {
      const tocouRecente = atacantes > 0 || tempo - e.ultimoToqueAtaque <= REGRAS_ESCOLTA.janelaProrrogacao;
      if (tocouRecente) {
        e.prorrogacao = true;
        e.pavioProrrogacao = 1;
        e.tempoEmProrrogacao = 0;
        eventos.push({ type: 'prorrogacao', ativa: true });
      } else {
        e.vencedor = 1;
        e.motivoFim = `Tempo esgotado (${e.checkpointsCapturados}/3 checkpoints · ${e.distanciaMaxima.toFixed(1)} m).`;
        eventos.push({ type: 'fimPartida', vencedor: 1, motivo: e.motivoFim });
      }
    }
  } else {
    e.tempoEmProrrogacao += dt;
    if (atacantes > 0) {
      e.pavioProrrogacao = 1;
    } else {
      const pavio = duracaoPavioProrrogacao(
        e.tempoEmProrrogacao,
        REGRAS_ESCOLTA.pavioInicial,
        REGRAS_ESCOLTA.pavioMinimo,
        REGRAS_ESCOLTA.inicioAceleracaoProrrogacao,
      );
      e.pavioProrrogacao = Math.max(0, e.pavioProrrogacao - dt / pavio);
      if (e.pavioProrrogacao <= 0) {
        e.prorrogacao = false;
        e.vencedor = 1;
        e.motivoFim = `Fim da Prorrogação (${e.checkpointsCapturados}/3 checkpoints · ${e.distanciaMaxima.toFixed(1)} m).`;
        eventos.push({ type: 'prorrogacao', ativa: false });
        eventos.push({ type: 'fimPartida', vencedor: 1, motivo: e.motivoFim });
      }
    }
  }

  return { eventos, curarDaCarga, reiniciarRodada: false };
}

function atualizarControle(
  c,
  atores,
  tempo,
  dt,
) {
  const eventos = [];
  if (c.vencedor !== null) return { eventos, curarDaCarga: [], reiniciarRodada: false };

  if (c.intervaloRodada > 0) {
    c.intervaloRodada = Math.max(0, c.intervaloRodada - dt);
    if (c.intervaloRodada <= 0) {
      c.rodada++;
      c.progresso = [0, 0];
      c.dono = null;
      c.capturandoTime = null;
      c.progressoCaptura = 0;
      c.desbloqueioRestante = REGRAS_CONTROLE.tempoDesbloqueio;
      c.jogadoresNoPonto = [0, 0];
      c.contestado = false;
      c.ultimoToque = [-Infinity, -Infinity];
      c.prorrogacao = false;
      c.pavioProrrogacao = 1;
      c.tempoEmProrrogacao = 0;
      c.vencedorRodadaAnterior = null;
      return { eventos, curarDaCarga: [], reiniciarRodada: true };
    }
    return { eventos, curarDaCarga: [], reiniciarRodada: false };
  }

  let azul = 0;
  let vermelho = 0;
  for (const ator of atores) {
    if (!ator.alive) continue;
    if (!noRaioHorizontal(ator.pos, c.centro, c.raio, REGRAS_CONTROLE.alturaRaio)) continue;
    if (ator.team === 0) azul++;
    else vermelho++;
  }
  c.jogadoresNoPonto = [azul, vermelho];

  if (c.desbloqueioRestante > 0) {
    c.desbloqueioRestante = Math.max(0, c.desbloqueioRestante - dt);
    c.contestado = false;
    return { eventos, curarDaCarga: [], reiniciarRodada: false };
  }

  if (azul > 0) c.ultimoToque[0] = tempo;
  if (vermelho > 0) c.ultimoToque[1] = tempo;
  c.contestado = azul > 0 && vermelho > 0;

  // Captura do ponto (neutra ou tomada do adversário).
  if (!c.contestado) {
    const desafiante = azul > 0 && c.dono !== 0 ? 0 : vermelho > 0 && c.dono !== 1 ? 1 : null;
    if (desafiante !== null) {
      if (c.capturandoTime !== desafiante) {
        c.capturandoTime = desafiante;
        c.progressoCaptura = 0;
      }
      const qtd = Math.min(3, c.jogadoresNoPonto[desafiante]);
      const mult = REGRAS_CONTROLE.multiplicadores[qtd];
      c.progressoCaptura = Math.min(1, c.progressoCaptura + (dt / REGRAS_CONTROLE.tempoCapturaBase) * mult);
      if (c.progressoCaptura >= 1) {
        c.dono = desafiante;
        c.capturandoTime = null;
        c.progressoCaptura = 0;
        eventos.push({ type: 'pontoCapturado', time: desafiante });
        if (c.prorrogacao && c.progresso[desafiante] < 99) {
          c.prorrogacao = false;
          c.pavioProrrogacao = 1;
          c.tempoEmProrrogacao = 0;
          eventos.push({ type: 'prorrogacao', ativa: false });
        }
      }
    } else if (c.progressoCaptura > 0) {
      c.progressoCaptura = Math.max(0, c.progressoCaptura - REGRAS_CONTROLE.decaimentoCaptura * dt);
      if (c.progressoCaptura === 0) c.capturandoTime = null;
    }
  }

  // Acúmulo de porcentagem (0% → 100%) e Prorrogação aos 99%.
  if (c.dono !== null) {
    const dono = c.dono;
    const outro = dono === 0 ? 1 : 0;
    const outroNoPonto = c.jogadoresNoPonto[outro] > 0;
    const outroTocouRecente = tempo - c.ultimoToque[outro] <= REGRAS_CONTROLE.janelaProrrogacao;
    let rodadaVencida = false;

    if (!c.prorrogacao) {
      c.progresso[dono] += REGRAS_CONTROLE.taxaProgresso * dt;
      if (c.progresso[dono] >= 99) {
        if (outroNoPonto || outroTocouRecente) {
          c.progresso[dono] = 99;
          c.prorrogacao = true;
          c.pavioProrrogacao = 1;
          c.tempoEmProrrogacao = 0;
          eventos.push({ type: 'prorrogacao', ativa: true });
        } else if (c.progresso[dono] >= 100) {
          c.progresso[dono] = 100;
          rodadaVencida = true;
        }
      }
    } else {
      c.tempoEmProrrogacao += dt;
      if (outroNoPonto) {
        c.pavioProrrogacao = 1;
      } else {
        const pavio = duracaoPavioProrrogacao(
          c.tempoEmProrrogacao,
          REGRAS_CONTROLE.pavioInicial,
          REGRAS_CONTROLE.pavioMinimo,
          REGRAS_CONTROLE.inicioAceleracaoProrrogacao,
        );
        c.pavioProrrogacao = Math.max(0, c.pavioProrrogacao - dt / pavio);
        if (c.pavioProrrogacao <= 0) {
          c.progresso[dono] = 100;
          c.prorrogacao = false;
          eventos.push({ type: 'prorrogacao', ativa: false });
          rodadaVencida = true;
        }
      }
    }

    if (rodadaVencida) {
      c.rodadas[dono]++;
      c.vencedorRodadaAnterior = dono;
      eventos.push({ type: 'fimRodada', vencedor: dono, placar: [c.rodadas[0], c.rodadas[1]], rodada: c.rodada });
      if (c.rodadas[dono] >= REGRAS_CONTROLE.rodadasParaVencer) {
        c.vencedor = dono;
        const nomeTime = dono === 0 ? 'Time Azul' : 'Time Vermelho';
        c.motivoFim = `${nomeTime} venceu a partida (${c.rodadas[0]} × ${c.rodadas[1]})!`;
        eventos.push({ type: 'fimPartida', vencedor: dono, motivo: c.motivoFim });
      } else {
        c.intervaloRodada = REGRAS_CONTROLE.intervaloEntreRodadas;
      }
    }
  }

  return { eventos, curarDaCarga: [], reiniciarRodada: false };
}

module.exports = { REGRAS_ESCOLTA, REGRAS_CONTROLE, criarEstadoModo, atualizarModo, amostrarRota };
