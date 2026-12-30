using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Interface;
using Forge.Montagne;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Bataille
{
    // Un ouvrage de la place que la main montre : un pan de mur ou une porte, par son rang au monde ; ou rien.
    public readonly struct OuvrageVise : IEquatable<OuvrageVise>
    {
        readonly int cle; // 0, rien ; positif, un pan ; négatif, une porte
        OuvrageVise(int cle) { this.cle = cle; }
        public static OuvrageVise Pan(int rang) => new OuvrageVise(rang + 1); public static OuvrageVise Porte(int rang) => new OuvrageVise(-rang - 1);
        public bool Rien => cle == 0; public bool EstUnPan => cle > 0; public bool EstUnePorte => cle < 0; public int Rang => math.abs(cle) - 1;
        public bool Equals(OuvrageVise o) => cle == o.cle; public override bool Equals(object o) => o is OuvrageVise v && Equals(v); public override int GetHashCode() => cle;
        public static bool operator ==(OuvrageVise a, OuvrageVise b) => a.cle == b.cle; public static bool operator !=(OuvrageVise a, OuvrageVise b) => a.cle != b.cle;
    }

    // Ce que la main du joueur fait d'une place assaillie : quel ouvrage elle montre, et l'ordre qu'elle y donne, selon qu'il l'attaque ou qu'il la tient. Le monde seul dit si l'ordre se peut.
    public sealed class MainSurLaPlace
    {
        const float PAR_TROUPE = 30, PASSAGE = 6, DEVANT = 1.8f, DERRIERE = 1.4f, AU_BORD = 0.8f; // ce qu'une troupe prend de mur ; à combien d'un ouvrage on entre ; ce qui se vise autour de lui
        public readonly PlaceDeCombat Place; public readonly bool Assaille; readonly Film film; readonly float2[] contour;

        // `assaille` : le joueur est celui qui l'attaque.
        public MainSurLaPlace(PlaceDeCombat place, Film film, bool assaille) { Place = place; this.film = film; Assaille = assaille; contour = place.Lue.Contour.Select(p => (float2)p).ToArray(); }

        // L'état de l'ouvrage au dernier pas que le monde a joué : c'est de lui qu'un ordre doit tenir compte.
        EtatDePlace Etat => film.Pas(film.Dernier).Place;
        public int Echelles => Etat.Echelles; public int Beliers => film.Bataille.Moyens?.Beliers ?? 0; // ce que l'assaillant a encore d'échelles à dresser, et ce qu'il a bâti de béliers
        public static float Reste(EtatDePlace etat, OuvrageVise v) { float reste = 1; foreach (var d in etat.Degats) if (d.EstUnPan == v.EstUnPan && d.Rang == v.Rang) reste = math.min(reste, d.Reste); return reste; }
        // On y passe : le mur est percé, la porte brisée ou ouverte.
        public static bool Passe(EtatDePlace etat, OuvrageVise v) => !v.Rien && (Reste(etat, v) <= 0 || v.EstUnePorte && Array.IndexOf(etat.Ouvertes, v.Rang) >= 0);

        // ---------- Montrer ----------

        // L'ouvrage où tombe le regard, à ce point du décor.
        public OuvrageVise Sous(Vector3 vu)
        {
            var p = new float2(vu.x, vu.z); var portes = Place.Portes; for (int k = 0; k < portes.Length; k++) if (portes[k] != null) { float2 e = p - portes[k].Milieu, n = portes[k].Dehors; if (math.abs(math.dot(e, Rangs.Droite(n))) < Ouvrages.PORTE_LARGE / 2 + AU_BORD && math.abs(math.dot(e, n)) < Ouvrages.PORTE_PROFONDE / 2 + DEVANT) return OuvrageVise.Porte(k); }
            for (int k = 0; k < Place.Pans.Length; k++)
            {
                var m = Place.Pans[k]; if (m == null) continue; float2 e = p - m.a; float s = math.dot(e, m.Sens), z = math.dot(e, m.Dedans); if (s < 0 || s > m.Longueur) continue; if (m.Perce) { if (math.abs(s - m.Longueur / 2) < Remparts.BRECHE / 2 && z > -PASSAGE && z < PASSAGE) return OuvrageVise.Pan(k); } if (z > -DEVANT && z < Ouvrages.EPAISSEUR + DERRIERE) return OuvrageVise.Pan(k);
            }
            return default;
        }
        // Ce point est dans les murs.
        public bool Dedans(float2 p) { bool la = false; for (int i = 0, j = contour.Length - 1; i < contour.Length; j = i++) if (contour[i].y > p.y != contour[j].y > p.y && p.x < (contour[j].x - contour[i].x) * (p.y - contour[i].y) / (contour[j].y - contour[i].y) + contour[i].x) la = !la; return la; }

        // Où l'on est quand on vient de passer cet ouvrage, ou quand on le garde de l'intérieur.
        public float2 Derriere(OuvrageVise v) => v.EstUnPan ? Place.Pans[v.Rang].Ou(Place.Pans[v.Rang].Longueur / 2, PASSAGE) : Place.Portes[v.Rang].Milieu - Place.Portes[v.Rang].Dehors * (Ouvrages.PORTE_PROFONDE / 2 + PASSAGE / 2);
        // Où l'on se tient pour l'attaquer.
        public float2 Devant(OuvrageVise v) => v.EstUnPan ? Place.Pans[v.Rang].Ou(Place.Pans[v.Rang].Longueur / 2, -PASSAGE / 2) : Place.Portes[v.Rang].Milieu + Place.Portes[v.Rang].Dehors * (Ouvrages.PORTE_PROFONDE / 2 + PASSAGE / 2);

        // ---------- Ordonner ----------

        // Ce qu'on ferait de cet ouvrage. `icone` : son signe dans l'écran.
        public (string ordre, string dit, string icone) Geste(OuvrageVise v)
        {
            bool passe = Passe(Etat, v); if (Assaille) return passe ? (OrdreDeTroupe.AVANCER, v.EstUnPan ? "Entrer par la brèche" : "Entrer par la porte", "Cabinet/pas") : v.EstUnPan ? (OrdreDeTroupe.ESCALADER, "Escalader ce mur", "Bataille/echelle") : (OrdreDeTroupe.ENFONCER, "Enfoncer la porte", "Bataille/belier");
            return passe || v.EstUnePorte ? (OrdreDeTroupe.AVANCER, v.EstUnPan ? "Tenir la brèche" : "Tenir la porte", "Bataille/tenir") : (OrdreDeTroupe.GARNIR, "Garnir ce mur", "Bataille/garnison");
        }

        // Les ordres que ces troupes en reçoivent. Plusieurs sur un même mur se partagent les pans voisins.
        public List<OrdreDeTroupe> Ordonner(IReadOnlyList<TroupeEnMain> troupes, OuvrageVise v)
        {
            string ordre = Geste(v).ordre; if (ordre == OrdreDeTroupe.AVANCER) { float2 la = Derriere(v); return troupes.Select(t => new OrdreDeTroupe { Troupe = t.troupe, Ordre = ordre, Vers = new Vector2(la.x, la.y) }).ToList(); }
            if (v.EstUnePorte) return troupes.Select(t => new OrdreDeTroupe { Troupe = t.troupe, Ordre = ordre, Cible = v.Rang }).ToList(); return Repartir(troupes, v.Rang).Select(r => new OrdreDeTroupe { Troupe = r.troupe, Ordre = ordre, Cible = r.pan }).ToList();
        }

        // Une troupe prend trente mètres de mur : quand le pan montré est plein, les autres vont à ses voisins, sans se croiser.
        public List<(int troupe, int pan)> Repartir(IReadOnlyList<TroupeEnMain> troupes, int pan)
        {
            var etat = Etat; int n = Place.Pans.Length; bool ferme = Place.Foulee.ferme; var places = new List<(int ecart, int pan)>();
            void Prendre(int ecart) { int k = pan + ecart; if (ferme) k = ((k % n) + n) % n; if (k < 0 || k >= n || Place.Pans[k] == null || Passe(etat, OuvrageVise.Pan(k)) || Assaille && !Place.Lue.Pans[k].Abordable) return; for (int c = math.max(1, (int)math.round(Place.Pans[k].Longueur / PAR_TROUPE)); c > 0 && places.Count < troupes.Count; c--) places.Add((ecart, k)); }
            Prendre(0); for (int e = 1; e <= n / 2 && places.Count < troupes.Count; e++) { Prendre(e); Prendre(-e); } while (places.Count < troupes.Count) places.Add((0, pan));
            float2 sens = Place.Pans[pan].Sens; var rangees = troupes.OrderBy(t => math.dot(t.centre, sens)).ThenBy(t => t.troupe).ToList(); return places.OrderBy(p => p.ecart).Select((p, i) => (rangees[i].troupe, p.pan)).ToList();
        }

        // Dans la ville, un groupe se resserre autour de l'endroit montré : les rues ne lui laissent pas garder sa forme.
        public List<Rendezvous> Deplacer(IReadOnlyList<TroupeEnMain> troupes, float2 but)
        {
            float large = 0; float2 milieu = 0; foreach (var t in troupes) milieu += t.centre / troupes.Count; foreach (var t in troupes) large = math.max(large, math.distance(t.centre, milieu)); float serre = math.min(1, 13 * math.sqrt(troupes.Count) / math.max(1, large)); return troupes.Select(t => DansLaRue(t, but + (t.centre - milieu) * (troupes.Count > 1 ? serre : 0))).ToList();
        }
        // La file qu'une troupe y ferait : dans la rue la plus proche, large comme elle.
        Rendezvous DansLaRue(TroupeEnMain t, float2 p)
        {
            var (voie, s, _) = Place.Voirie.Pres(p); float2 ici = Place.Voirie.Ou(voie, s), sens = math.normalizesafe(Place.Voirie.Ou(voie, s + 1) - Place.Voirie.Ou(voie, s - 1), t.face); if (math.dot(sens, ici - t.centre) < 0) sens = -sens; float large = math.min(t.front, math.max(2.4f, Place.Voirie.Largeur(voie) - 1)); int files = math.max(1, (int)(large / t.espacement)); return new Rendezvous { troupe = t.troupe, centre = ici, face = sens, front = files * t.espacement, profondeur = math.min(45, Rangs.Nombre(t.hommes, files) * t.ecart) };
        }

        // ---------- Dire ----------

        // Ce qu'on sait d'un ouvrage à l'instant montré, et le geste que la main y ferait. `ordonne` : elle tient des troupes qui écoutent.
        public Bulle Fiche(OuvrageVise v, MiseEnScene scene, bool ordonne)
        {
            var etat = film.Pas(film.Temps >= film.Fin ? film.Dernier : film.Intervalle).Place; bool passe = Passe(etat, v); float reste = Reste(etat, v); string nom = v.EstUnPan ? passe ? "Brèche" : "Mur" : Place.Lue.Portes[v.Rang].Nom ?? "Porte"; bool brisee = v.EstUnePorte && reste <= 0; var b = new Bulle(nom, v.EstUnPan ? null : brisee ? "Brisée" : passe ? "Ouverte" : "Close");
            if (!passe) b.Ligne("Solidité", reste > 0 && reste < 0.01f ? "moins de 1 %" : MotsDeBataille.PourCent(reste), reste < 0.34f ? Ton.Mauvais : reste < 0.67f ? Ton.Attention : Ton.Bon);
            if (v.EstUnPan && !passe)
            {
                int dessus = 0, echelles = 0; for (int i = 0; i < scene.Vues.Count; i++) { var t = scene.Vues[i]; if (t.pan != v.Rang) continue; if (t.lieu == LieuDeTroupe.Mur) dessus += scene.Hommes.Debout(i); else if (t.lieu == LieuDeTroupe.Dehors) echelles += t.echelles; } b.Ligne("Dessus", MotsDuPays.Hommes(dessus)); if (echelles > 0) b.Ligne("Échelles", TexteDuMonde.Nombre(echelles)); if (Assaille && !Place.Lue.Pans[v.Rang].Abordable) return b.Non("la pente est trop raide devant ce mur");
            }
            if (ordonne) b.Ligne("Clic droit", Geste(v).dit, Ton.Titre); return b;
        }

        // ---------- Tracer ----------

        // Souligne un ouvrage : la crête d'un mur, le passage d'une porte ou d'une brèche.
        public void Souligner(Marques marques, OuvrageVise v, Color c, float part)
        {
            if (v.EstUnPan && !Place.Pans[v.Rang].Perce)
            {
                var p = Place.Pans[v.Rang]; float crete = Ouvrages.CHEMIN + (p.hourde ? 3.3f : 2.05f); for (int k = 0; k < p.pieds.Length; k++) marques.EnHaut(p.Ou(p.debut + k * p.pas, 0.33f), p.Ou(p.debut + (k + 1) * p.pas, 0.33f), p.pieds[k] + crete, p.pieds[k] + crete, 0.2f, 3, c, part); return;
            }
            float demi = v.EstUnPan ? Remparts.BRECHE / 2 - 1 : 2.4f; float2 devant = Devant(v), derriere = Derriere(v), sens = math.normalize(derriere - devant), large = Rangs.Droite(sens) * demi; marques.Trait(devant - large, derriere - large, 0.16f, 3, c, part); marques.Trait(devant + large, derriere + large, 0.16f, 3, c, part);
        }
    }
}
