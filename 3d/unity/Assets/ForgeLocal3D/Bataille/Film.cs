using System;
using System.Collections.Generic;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Bataille
{
    // Une troupe entre deux pas du monde : où elle est à cet instant, ce qu'elle fait, à quelle allure elle va.
    public struct TroupeAuFilm
    {
        public float2 centre, face, elan;       // `elan` : sa vitesse, en m/s de bataille
        public float front, profondeur, peur, fatigue;
        public int hommes;                      // ceux que le monde compte au bout de cet intervalle
        public int cible; public Attitude attitude;
        public LieuDeTroupe lieu; public int voie, pan, echelles; public float passes; // `passes` : combien d'hommes ont passé un mur par les échelles, à cet instant
    }

    // Les pas servis, joués comme un film : entre deux pas, chaque troupe glisse de l'un à l'autre. Il ne calcule aucune issue : au bout
    // d'un pas, tout est là où le monde l'a mis. Il s'arrête au dernier pas reçu.
    public sealed class Film
    {
        public readonly BatailleLue Bataille; readonly List<PasDeBataille> pas = new List<PasDeBataille>();
        public float PasS => Bataille.PasS;
        public double Temps { get; private set; }                       // en secondes de bataille, depuis le premier pas
        public double Fin => (pas.Count - 1) * (double)PasS;            // jusqu'où le monde a joué
        public int Dernier => pas.Count - 1;
        public PasDeBataille Pas(int k) => pas[k];
        public int Intervalle => Mathf.Clamp((int)(Temps / PasS), 0, Mathf.Max(0, pas.Count - 2)); // du pas de ce rang au suivant
        public IReadOnlyList<OrdreInscrit> Ordres { get; private set; } = Array.Empty<OrdreInscrit>(); // le journal des ordres, comme le monde l'a tenu
        public IssueDeBataille Issue { get; private set; }                 // comment elle finit au dernier pas ; nulle tant que le monde ne l'a pas dit
        public float Part => pas.Count < 2 ? 0 : Mathf.Clamp01((float)(Temps / PasS - Intervalle));

        public Film(BatailleLue bataille)
        {
            Bataille = bataille ?? throw new ArgumentNullException(nameof(bataille)); if (bataille.Deroulement.Count == 0) throw new InvalidOperationException("une bataille sans son premier pas"); Ajouter(bataille.Deroulement, bataille.Issue, bataille.Ordres);
        }

        // Les pas qui suivent, tels que le monde vient de les jouer. Un pas déjà connu se passe ; un trou se refuse.
        public void Ajouter(IReadOnlyList<PasDeBataille> suite, IssueDeBataille issue = null, IReadOnlyList<OrdreInscrit> ordres = null)
        {
            Issue = issue ?? Issue; Ordres = ordres ?? Ordres;
            foreach (var p in suite)
            {
                if (pas.Count > 0 && p.Pas <= pas[pas.Count - 1].Pas) continue; int attendu = pas.Count == 0 ? p.Pas : pas[pas.Count - 1].Pas + 1;
                if (p.Pas != attendu) throw new InvalidOperationException("le pas " + attendu + " manque au film : reçu le pas " + p.Pas); pas.Add(p);
            }
        }

        // Avance de `duree` secondes de bataille ; rend ce qu'il a pu en jouer.
        public double Avancer(double duree) { double avant = Temps; Temps = Math.Min(Fin, Temps + Math.Max(0, duree)); return Temps - avant; }
        public void AllerA(double temps) => Temps = Math.Max(0, Math.Min(Fin, temps));

        // Une troupe à cet instant. L'attitude d'un pas dit ce qu'elle a fait pour y arriver : c'est elle qui se joue pendant l'intervalle.
        public TroupeAuFilm Troupe(int i)
        {
            int k = Intervalle; var a = pas[k].Troupes[i]; var b = pas[Mathf.Min(k + 1, pas.Count - 1)].Troupes[i]; float t = Part;
            float2 va = a.Place, vb = b.Place, fa = a.Face, fb = b.Face; float tour = Mathf.DeltaAngle(math.degrees(math.atan2(fa.x, fa.y)), math.degrees(math.atan2(fb.x, fb.y))) * t; math.sincos(math.radians(math.degrees(math.atan2(fa.x, fa.y)) + tour), out float s, out float c);
            return new TroupeAuFilm
            {
                centre = math.lerp(va, vb, t), face = new float2(s, c), elan = pas.Count < 2 || Temps >= Fin ? float2.zero : (vb - va) / PasS, front = math.lerp(a.Front, b.Front, t), profondeur = math.lerp(a.Profondeur, b.Profondeur, t), peur = math.lerp(a.Peur, b.Peur, t), fatigue = math.lerp(a.Fatigue, b.Fatigue, t),
                hommes = b.Hommes, cible = b.Cible, attitude = b.Attitude, lieu = b.Lieu, voie = b.Voie, pan = b.Pan, echelles = b.Echelles, passes = b.Echelles == 0 ? 0 : math.lerp(a.Echelles > 0 && a.Pan == b.Pan ? a.Franchis : 0, b.Franchis, t),
            };
        }
    }
}
