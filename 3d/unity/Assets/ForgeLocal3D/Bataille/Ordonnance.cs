using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using Unity.Mathematics;

namespace Forge.Bataille
{
    // Une troupe telle que le geste la prend : où elle est, combien elle compte, comment elle se range.
    public struct TroupeEnMain { public int troupe, hommes; public ArmeDeTroupe arme; public float2 centre, face; public float front, profondeur, espacement, ecart; }

    // Où un geste mène une troupe : son centre, ce qu'elle regarde, son front. `large` : le geste a choisi ce front ; sinon elle garde le sien.
    public struct Rendezvous { public int troupe; public float2 centre, face; public float front, profondeur; public bool large; }

    // Ce qu'un geste de la souris demande à des troupes : aller là, ou se ranger sur ce trait. Rien ici ne dit si elles y arriveront ; le monde seul le décide.
    public static class Ordonnance
    {
        public const float INTERVALLE = 8, DEVANT = 30, AILE = 14, DERRIERE = 9, SUR_PLACE = 12, TROP_COURT = 4;
        const float ECART_AU_PLUS = 26; // entre deux troupes d'un trait plus long que leurs fronts
        // Les rangs d'une troupe, du front le plus large au plus étroit qu'on lui donne : piétons, tireurs, cavaliers.
        static readonly int[] RANGS_AU_MOINS = { 3, 2, 1 }, RANGS_AU_PLUS = { 12, 6, 5 };

        // Le groupe va là en gardant sa forme, tourné vers où il marche. Tout près, il garde ce qu'il regarde.
        public static List<Rendezvous> Deplacer(IReadOnlyList<TroupeEnMain> choisies, float2 but)
        {
            var sortie = new List<Rendezvous>(); if (choisies.Count == 0) return sortie; float2 milieu = 0, face = 0; foreach (var t in choisies) { milieu += t.centre; face += t.face; } milieu /= choisies.Count; face = math.lengthsq(face) > 1e-4f ? math.normalize(face) : choisies[0].face;
            float2 vers = but - milieu, neuve = math.length(vers) > SUR_PLACE ? math.normalize(vers) : face, droite = Rangs.Droite(face), droiteNeuve = Rangs.Droite(neuve);
            foreach (var t in choisies) { float2 e = t.centre - milieu; sortie.Add(new Rendezvous { troupe = t.troupe, centre = but + droiteNeuve * math.dot(e, droite) + neuve * math.dot(e, face), face = neuve, front = t.front, profondeur = t.profondeur }); }
            return sortie;
        }

        // Le groupe se range sur le trait de `a` à `b`, dos à qui le tire de gauche à droite : les piétons sur le trait, les tireurs devant eux, les cavaliers aux deux ailes.
        public static List<Rendezvous> Aligner(IReadOnlyList<TroupeEnMain> choisies, float2 a, float2 b)
        {
            float loin = math.distance(a, b); if (loin < TROP_COURT) return Deplacer(choisies, (a + b) / 2); float2 sens = (b - a) / loin, face = new float2(-sens.y, sens.x), milieu = (a + b) / 2; var sortie = new List<Rendezvous>(); if (choisies.Count == 0) return sortie;
            List<TroupeEnMain> De(ArmeDeTroupe arme) => choisies.Where(t => t.arme == arme).OrderBy(t => math.dot(t.centre, sens)).ThenBy(t => t.troupe).ToList(); var pietons = De(ArmeDeTroupe.Pietons); var tireurs = De(ArmeDeTroupe.Tireurs); var cavaliers = De(ArmeDeTroupe.Cavaliers);
            if (pietons.Count == 0 && tireurs.Count == 0) { Ranger(cavaliers, milieu, sens, face, loin, sortie); return sortie; }
            float gauche, droite; if (pietons.Count > 0) { (gauche, droite) = Ranger(pietons, milieu, sens, face, loin, sortie); if (tireurs.Count > 0) { var (g, d) = Ranger(tireurs, milieu + face * DEVANT, sens, face, loin, sortie); gauche = math.min(gauche, g); droite = math.max(droite, d); } } else (gauche, droite) = Ranger(tireurs, milieu, sens, face, loin, sortie);
            // Une moitié des cavaliers à chaque aile, hors du trait.
            int moitie = cavaliers.Count / 2; float x = gauche - AILE; for (int i = moitie - 1; i >= 0; i--) { var t = cavaliers[i]; sortie.Add(Poser(t, milieu + sens * (x - t.front / 2), face, t.front, false)); x -= t.front + AILE; } x = droite + AILE; for (int i = moitie; i < cavaliers.Count; i++) { var t = cavaliers[i]; sortie.Add(Poser(t, milieu + sens * (x + t.front / 2), face, t.front, false)); x += t.front + AILE; }
            return sortie;
        }

        static float Mini(TroupeEnMain t) => t.espacement * math.ceil(t.hommes / (float)RANGS_AU_PLUS[(int)t.arme]);
        static float Maxi(TroupeEnMain t) => t.espacement * math.ceil(t.hommes / (float)RANGS_AU_MOINS[(int)t.arme]);

        // Partage cette longueur entre ces troupes, selon leurs hommes ; trop courte, elle les met sur plusieurs lignes, l'une derrière l'autre. Rend ce qu'elles en couvrent, à gauche et à droite du milieu.
        static (float gauche, float droite) Ranger(List<TroupeEnMain> troupes, float2 milieu, float2 sens, float2 face, float longueur, List<Rendezvous> sortie)
        {
            int lignes = 1; for (; lignes < troupes.Count; lignes++) if (Lignes(troupes, lignes).All(l => l.Sum(Mini) + (l.Count - 1) * INTERVALLE <= longueur)) break;
            float recul = 0, gauche = 0, droite = 0;
            foreach (var ligne in Lignes(troupes, lignes))
            {
                float place = longueur - (ligne.Count - 1) * INTERVALLE; var fronts = Partager(ligne, place); float pris = fronts.Sum(), entre = ligne.Count > 1 ? math.min(ECART_AU_PLUS, math.max(INTERVALLE, (longueur - pris) / (ligne.Count - 1))) : 0, total = pris + entre * (ligne.Count - 1), x = -total / 2, profond = 0; gauche = math.min(gauche, x); droite = math.max(droite, -x);
                for (int i = 0; i < ligne.Count; i++) { var r = Poser(ligne[i], milieu + sens * (x + fronts[i] / 2) - face * recul, face, fronts[i], true); sortie.Add(r); profond = math.max(profond, r.profondeur); x += fronts[i] + entre; }
                recul += profond + DERRIERE;
            }
            return (gauche, droite);
        }
        static IEnumerable<List<TroupeEnMain>> Lignes(List<TroupeEnMain> troupes, int n) { int par = (troupes.Count + n - 1) / n; for (int i = 0; i < troupes.Count; i += par) yield return troupes.Skip(i).Take(par).ToList(); }

        // Chacune sa part, jamais plus large ni plus étroite que ses rangs ne le permettent ; ce que l'une ne peut prendre revient aux autres.
        static float[] Partager(List<TroupeEnMain> ligne, float place)
        {
            var fronts = new float[ligne.Count]; var fixes = new bool[ligne.Count];
            for (int tour = 0; tour <= ligne.Count; tour++)
            {
                float reste = place, poids = 0; for (int i = 0; i < ligne.Count; i++) if (fixes[i]) reste -= fronts[i]; else poids += ligne[i].hommes * ligne[i].espacement; if (poids <= 0) break; bool borne = false;
                for (int i = 0; i < ligne.Count; i++) if (!fixes[i]) { float part = math.max(0, reste) * ligne[i].hommes * ligne[i].espacement / poids, bas = Mini(ligne[i]), haut = Maxi(ligne[i]); fronts[i] = math.clamp(part, bas, haut); if (part < bas || part > haut) { fixes[i] = true; borne = true; } }
                if (!borne) break;
            }
            return fronts;
        }
        static Rendezvous Poser(TroupeEnMain t, float2 centre, float2 face, float front, bool large) { int files = math.clamp((int)(front / t.espacement + 0.5f), 1, math.max(1, t.hommes)); return new Rendezvous { troupe = t.troupe, centre = centre, face = face, front = front, profondeur = large ? Rangs.Nombre(t.hommes, files) * t.ecart : t.profondeur, large = large }; }

        // Un clic sur un ennemi : on lui tire dessus, ou on le charge.
        public static List<OrdreDeTroupe> Attaquer(IEnumerable<TroupeEnMain> choisies, int cible) => choisies.Select(t => new OrdreDeTroupe { Troupe = t.troupe, Ordre = t.arme == ArmeDeTroupe.Tireurs ? OrdreDeTroupe.TIRER : OrdreDeTroupe.CHARGER, Cible = cible }).ToList();
        public static List<OrdreDeTroupe> Aller(IEnumerable<Rendezvous> places, float2 demi) => places.Select(p => { float2 c = math.clamp(p.centre, -demi, demi); return new OrdreDeTroupe { Troupe = p.troupe, Ordre = OrdreDeTroupe.AVANCER, Vers = new UnityEngine.Vector2(c.x, c.y), Face = new UnityEngine.Vector2(p.face.x, p.face.y), Front = p.large ? p.front : (float?)null }; }).ToList();
        public static List<OrdreDeTroupe> Tous(IEnumerable<TroupeEnMain> choisies, string ordre) => choisies.Select(t => new OrdreDeTroupe { Troupe = t.troupe, Ordre = ordre }).ToList();
    }
}
