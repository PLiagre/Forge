using System;
using System.Collections.Generic;
using Forge.Pont;
using Unity.Mathematics;

namespace Forge.Bataille
{
    // Le film joué par des hommes. À chaque pas, le monde dit combien d'une troupe sont tombés et combien ont fui : autant d'hommes
    // tombent ou s'enfuient avant que le pas s'achève, chacun à son moment. Au bout d'un pas, ceux qui restent debout sont ceux du monde.
    public sealed class MiseEnScene : IDisposable
    {
        const float TOUT_PRES = 8;                                      // à moins de tant de mètres, deux troupes s'affrontent
        static readonly float[] DESORDRE = { 0.17f, 0.26f, 0.32f };     // par arme, ce que chacun s'écarte de sa place, en mètres

        public readonly Film Film; public readonly HommesDeBataille Hommes; public readonly AssautEnScene Assaut; readonly TroupeDeBataille[] troupes; // `Assaut` : nul en rase campagne
        struct Depart { public double quand; public int troupe; public bool tombe; }
        readonly List<Depart> departs = new List<Depart>(); int prochain, prepare = -1; Unity.Mathematics.Random alea; readonly float2[] arrieres = new float2[2]; readonly Relief relief;
        readonly TroupeAuFilm[] vues; public IReadOnlyList<TroupeAuFilm> Vues => vues;
        public readonly List<int> Tombes = new List<int>();             // ceux qui sont tombés à la dernière image
        public Action<int> AuPas = _ => { };                            // le film passe à cet intervalle : le décor montre ce que le pas d'où il part dit de la place

        public MiseEnScene(Film film, HommesDeBataille hommes, uint graine = 1, PlaceDeCombat place = null, Relief relief = default)
        {
            this.relief = relief; if (place != null) { Assaut = new AssautEnScene(film, place); hommes.Fouler(place.Foulee, relief); }
            Film = film; Hommes = hommes; troupes = film.Bataille.Troupes; vues = new TroupeAuFilm[troupes.Length]; alea = new Unity.Mathematics.Random(math.max(1, graine));
            // Les fuyards s'en vont du côté d'où leur armée est venue.
            var milieux = new float2[2]; var poids = new float[2]; var depart = film.Pas(0).Troupes; for (int i = 0; i < troupes.Length; i++) { int c = troupes[i].Camp; milieux[c] += (float2)depart[i].Place * math.max(1, depart[i].Hommes); poids[c] += math.max(1, depart[i].Hommes); }
            for (int c = 0; c < 2; c++) milieux[c] /= math.max(1, poids[c]); arrieres[0] = math.normalizesafe(milieux[0] - milieux[1], new float2(0, -1)); arrieres[1] = -arrieres[0];
            Entrer();
        }
        public void Dispose() => Hommes.Dispose();

        // Entre dans la bataille au moment du film : ceux qui sont tombés avant sont déjà à terre, là où leur troupe se battait.
        void Entrer()
        {
            int k0 = Film.Intervalle; Assaut?.Reprendre(k0); for (int i = 0; i < troupes.Length; i++) vues[i] = Film.Troupe(i); for (int i = 0; i < troupes.Length; i++) Hommes.Placer(i, Depuis(i, k0), troupes[i].HommesAuDepart);
            for (int k = 0; k < k0; k++)
                for (int i = 0; i < troupes.Length; i++)
                {
                    var a = Film.Pas(k).Troupes[i]; var b = Film.Pas(k + 1).Troupes[i]; float2 centre = b.Place, face = math.normalizesafe(b.Face, new float2(0, 1));
                    for (int n = b.Morts + b.Blesses - a.Morts - a.Blesses; n > 0; n--) { var local = new float2((alea.NextFloat() - 0.5f) * b.Front, (0.5f - alea.NextFloat() * alea.NextFloat()) * b.Profondeur + 0.8f); float cap = alea.NextFloat(-math.PI, math.PI); if (Assaut != null) Assaut.Gesir(i, k, local, cap, Hommes); else Hommes.Gesir(i, Rangs.AuMonde(local, centre, face), cap); }
                    for (int n = b.Fuyards - a.Fuyards; n > 0; n--) Hommes.Oublier(i);
                }
            for (int i = 0; i < troupes.Length; i++) Hommes.Placer(i, Depuis(i, k0), Hommes.Debout(i)); prepare = k0 - 1; Voir();
        }

        // Une troupe se tient où la mettait le pas d'où part l'intervalle, sur son mur ou dans sa rue ; celle qui dresse ses échelles pendant qu'il dure est déjà à leur pied.
        TroupeEnMarche Depuis(int i, int k0) => vues[i].echelles > 0 ? EnMarche(i, vues[i], 1e3f, false) : EnMarche(i, Film.Pas(k0).Troupes[i]);
        TroupeEnMarche EnMarche(int i, in EtatDeTroupe e) => EnMarche(i, new TroupeAuFilm { centre = e.Place, face = math.normalizesafe(e.Face, new float2(0, 1)), front = e.Front, profondeur = e.Profondeur, attitude = e.Attitude, lieu = e.Lieu, voie = e.Voie, pan = e.Pan, echelles = e.Echelles, passes = e.Franchis, cible = e.Cible, hommes = e.Hommes }, 1e3f, false);
        TroupeEnMarche EnMarche(int i, in TroupeAuFilm v, float distance, bool victoire)
        {
            var t = troupes[i]; int files = math.max(1, (int)math.round(v.front / t.Espacement)); bool pres = distance < TOUT_PRES;
            var m = new TroupeEnMarche
            {
                camp = t.Camp, files = files, espacement = t.Espacement, ecart = t.EcartDesRangs, centre = v.centre, face = v.face, elan = v.elan, arriere = arrieres[t.Camp], attitude = v.attitude, lieu = v.lieu, engagee = pres || v.attitude == Attitude.Melee, distance = distance,
                tireurs = t.Arme == ArmeDeTroupe.Tireurs, montee = t.Arme == ArmeDeTroupe.Cavaliers, victoire = victoire, desordre = DESORDRE[(int)t.Arme] * (v.attitude == Attitude.Melee ? 1.6f : 1), pan = -1, franchi = -1, grimpe = -1,
            };
            return Assaut == null ? m : Assaut.Ranger(i, v, m, Hommes, vues);
        }

        // D'un bord à l'autre, la distance entre deux troupes en rectangle.
        static float Entre(in TroupeAuFilm a, in TroupeAuFilm b)
        {
            float2 d = b.centre - a.centre; float l = math.length(d); if (l < 0.1f) return 0; d /= l; float Demi(in TroupeAuFilm t) => (math.abs(math.dot(d, Rangs.Droite(t.face))) * t.front + math.abs(math.dot(d, t.face)) * t.profondeur) / 2; return math.max(0, l - Demi(a) - Demi(b));
        }

        void Voir()
        {
            bool finie = Film.Issue != null && Film.Temps >= Film.Fin; for (int i = 0; i < vues.Length; i++) vues[i] = Film.Troupe(i);
            for (int i = 0; i < vues.Length; i++)
            {
                float pres = 1e4f; for (int j = 0; j < vues.Length; j++) if (troupes[j].Camp != troupes[i].Camp && vues[j].hommes > 0 && vues[j].attitude != Attitude.Partie && vues[j].attitude != Attitude.Retiree) pres = math.min(pres, Entre(vues[i], vues[j]));
                Hommes.Mettre(i, EnMarche(i, vues[i], pres, finie && Film.Issue.Vainqueur == troupes[i].Camp));
            }
        }

        // Avance de `duree` secondes de bataille. Quand le film attend le monde, les hommes vivent sur place. Rend ce que le film en a joué.
        public double Avancer(double duree)
        {
            Tombes.Clear(); double joue = 0, reste = duree;
            // Un intervalle après l'autre : on ne saute par-dessus aucun, même à grande vitesse.
            while (true)
            {
                int k = Film.Intervalle; if (prepare != k && Film.Dernier > 0) { Tout(); Preparer(k); } double jusque = Math.Min(Film.Fin, (k + 1) * (double)Film.PasS), pas = Math.Min(reste, jusque - Film.Temps); if (pas <= 0) break;
                Film.Avancer(pas); joue += pas; reste -= pas; Partir(Film.Temps);
            }
            if (Assaut != null) { Assaut.Lever(Film.Temps, (float)duree); Hommes.Fouler(Assaut.Place.Foulee, relief); } Voir(); Hommes.Avancer((float)duree); return joue;
        }

        // Ceux dont l'heure est passée.
        void Partir(double temps) { for (; prochain < departs.Count && departs[prochain].quand <= temps + 1e-6; prochain++) { int h = Hommes.Perdre(departs[prochain].troupe, departs[prochain].tombe, alea.NextFloat()); if (h >= 0 && departs[prochain].tombe) Tombes.Add(h); } }
        void Tout() => Partir(double.MaxValue);

        // Qui quittera les rangs entre ce pas et le suivant, et quand. Un choc fait ses morts à la fin du pas où deux troupes se joignent ; une mêlée, tout du long.
        void Preparer(int k)
        {
            departs.Clear(); prochain = 0; prepare = k; AuPas(k); Assaut?.Preparer(k); double debut = k * (double)Film.PasS; var avant = Film.Pas(k); var apres = Film.Pas(k + 1);
            for (int i = 0; i < troupes.Length; i++)
            {
                var a = avant.Troupes[i]; var b = apres.Troupes[i]; bool vientAuContact = b.Attitude == Attitude.Melee && a.Attitude != Attitude.Melee; int tombes = b.Morts + b.Blesses - a.Morts - a.Blesses, partis = b.Fuyards - a.Fuyards;
                for (int n = 0; n < tombes; n++) departs.Add(new Depart { quand = debut + Film.PasS * (vientAuContact ? 0.55f + 0.45f * alea.NextFloat() : alea.NextFloat()), troupe = i, tombe = true });
                for (int n = 0; n < partis; n++) departs.Add(new Depart { quand = debut + Film.PasS * alea.NextFloat(), troupe = i, tombe = false });
                for (int n = partis; n < 0; n++) Hommes.Revenir(i);
            }
            departs.Sort((x, y) => x.quand != y.quand ? x.quand.CompareTo(y.quand) : x.troupe.CompareTo(y.troupe));
        }
    }
}
