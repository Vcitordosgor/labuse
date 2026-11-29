// RETOUCHES-1129 — le tracé de l'oiseau LABUSE et le pli de ses ailes, PARTAGÉS par l'animation
// d'ouverture (LogoIntro) et l'unique indicateur de chargement (Chargement, components/Loading.tsx).
// Les 19 points du tracé de l'oiseau. On les PLIE autour de l'axe du corps (x = 120) :
// l'angle croît avec l'éloignement du centre, donc le centre ne bouge jamais et l'aile se
// courbe comme une vraie aile. L'ancienne version faisait pivoter deux moitiés découpées,
// et au plus fort du battement un coin sombre s'ouvrait au milieu.
export const PTS: [number, number][] = [[2,15],[58,10],[100,18],[120,27],[140,18],[182,10],[238,15],[202,29],[162,40],[135,46],[127,49],[122,53],[120,60],[118,53],[113,49],[105,46],[78,40],[38,29],[2,15]];
const AXE = 120, PIVOT = 30, DEMI = 118, COURBE = 1.6;

export function plie(deg: number): string {
  const P = PTS.map(([x, y]) => {
    const u = (x - AXE) / DEMI
    const phi = (deg * Math.PI) / 180 * Math.pow(Math.abs(u), COURBE) * (u < 0 ? -1 : 1)
    const dx = x - AXE, dy = y - PIVOT, c = Math.cos(phi), s = Math.sin(phi)
    return [AXE + dx * c - dy * s, PIVOT + dx * s + dy * c] as [number, number]
  })
  const f = (i: number) => P[i]![0].toFixed(2) + ' ' + P[i]![1].toFixed(2)
  return `M${f(0)} C${f(1)} ${f(2)} ${f(3)} C${f(4)} ${f(5)} ${f(6)} C${f(7)} ${f(8)} ${f(9)} C${f(10)} ${f(11)} ${f(12)} C${f(13)} ${f(14)} ${f(15)} C${f(16)} ${f(17)} ${f(18)} Z`
}


// Battement « sur place » de l'indicateur de chargement : un cycle d'aile échantillonné (amplitude
// et rythme de l'ouverture : ±26°, ≈ 2,5 battements/s). Valeurs prêtes pour <animate attributeName="d">.
export const BATTEMENT_AMPL = 26
export const BATTEMENT_IMAGES: string[] = Array.from({ length: 13 }, (_, i) =>
  plie(BATTEMENT_AMPL * Math.sin((2 * Math.PI * i) / 12)))
