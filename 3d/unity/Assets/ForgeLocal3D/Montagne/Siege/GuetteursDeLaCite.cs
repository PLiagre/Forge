using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;
using Random = Unity.Mathematics.Random;

namespace Forge.Montagne
{
    // Ceux qui veillent sur les murs d'une ville assiégée : des arbalétriers et des hommes de vouge aux créneaux, serrés face au camp, rares derrière la ville ; un sur quatre fait sa ronde derrière eux.
    // Personne ne reste sur le pan que battent les machines, ni sur celui qui est tombé. Le monde dit la garnison : une ville sans hommes a des murs déserts.
    public sealed class GuetteursDeLaCite : MonoBehaviour
    {
        public static readonly string[] CORPS = { "arbaletrier", "vougier" };          // dans l'ordre de `ReglagesDeMontagne.gardes`
        public const int PAR_GUETTEUR = 10;                                            // d'une garnison, un homme sur dix veille ; les autres dorment, mangent ou travaillent
        const float SERRES = 6, RARES = 24, PARAPET = 0.76f, DERRIERE = 1.36f, BOUT = 1.2f; // les mètres de mur par homme, face au camp puis à l'opposé ; où ils se tiennent, depuis la face du mur ; ce qu'ils laissent aux deux bouts d'un pan

        public struct Poste { public PanDeMur pan; public PlanDuSiege.Homme homme; }

        GensAPoste gens; readonly Dictionary<PlanDuSiege.Homme, PanDeMur> sur = new Dictionary<PlanDuSiege.Homme, PanDeMur>(); double horloge;
        public int Nombre => gens?.Nombre ?? 0;

        // Où veille cette garnison, l'ennemi campant là. `battu` : le rang du pan que ses machines battent, −1 quand elles se taisent.
        public static List<Poste> Poster(IEnumerable<PanDeMur> pans, long garnison, int battu, float2 camp)
        {
            var tous = new List<(float rang, Poste poste)>();
            foreach (var p in pans)
            {
                if (p.Perce || p.rang == battu || p.ouvrage != ClientCite.ENCEINTE) continue;
                var r = new Random(p.graine * 7 + 5); float2 dehors = -p.Dedans; float face = math.smoothstep(0.1f, 0.8f, math.dot(dehors, math.normalize(camp - p.Milieu))), ecart = math.lerp(RARES, SERRES, face), demi = p.pas / 2;
                for (float s = p.debut + BOUT + r.NextFloat(0, ecart); s < p.Fin - BOUT; s += ecart * r.NextFloat(0.6f, 1.4f))
                {
                    // Un créneau est au quart et aux trois quarts de chaque module ; ceux qu'une pierre a entamés n'abritent plus personne.
                    float ici = p.debut + (math.floor((s - p.debut) / demi) + 0.5f) * demi; if (p.Entame((int)((ici - p.debut) / p.pas))) continue;
                    int corps = r.NextFloat() < 0.4f + 0.25f * face ? 0 : 1; bool ronde = r.NextFloat() < 0.25f; float cap = LieuxDeLaCite.Cap(dehors), rang = face + r.NextFloat(0, 0.5f); PlanDuSiege.Homme h;
                    PlanDuSiege.Etape Ici(float quand, float ou, float tourne, string geste) { float2 q = p.Ou(ou, ronde ? DERRIERE : PARAPET); return new PlanDuSiege.Etape { quand = quand, ou = new float3(q.x, p.Chemin(ou), q.y), cap = cap + tourne, geste = geste }; }
                    if (ronde)
                    {
                        float la = math.clamp(ici + r.NextFloat(12, 40) * (r.NextBool() ? 1 : -1), p.debut + BOUT, p.Fin - BOUT); h = new PlanDuSiege.Homme { corps = corps, tour = 2 * math.abs(la - ici) + r.NextFloat(16, 50), phase = r.NextFloat(), etapes = new[] { Ici(0, ici, 0, "garde"), Ici(0.5f, la, 0, "garde") } };
                    }
                    else
                    {
                        // Il regarde devant lui, puis d'un côté ou de l'autre ; face au camp, un arbalétrier met parfois en joue.
                        bool vise = corps == 0 && r.NextFloat() < face * 0.6f; float un = r.NextFloat(0.2f, 0.45f), deux = r.NextFloat(0.55f, 0.75f);
                        h = new PlanDuSiege.Homme { corps = corps, tour = r.NextFloat(24, 60), phase = r.NextFloat(), etapes = new[] { Ici(0, ici, r.NextFloat(-0.2f, 0.2f), "garde"), Ici(un, ici, r.NextFloat(-0.8f, 0.8f), "garde"), Ici(deux, ici, vise ? r.NextFloat(-0.15f, 0.15f) : r.NextFloat(-0.5f, 0.5f), vise ? "vise" : "garde") } };
                    }
                    tous.Add((rang, new Poste { pan = p, homme = h }));
                }
            }
            return tous.OrderByDescending(t => t.rang).Take((int)math.min(garnison / PAR_GUETTEUR, tous.Count)).Select(t => t.poste).ToList();
        }

        // Met ces hommes sur les murs, à la livrée du seigneur de la ville.
        public void Garnir(VilleDeMontagne ville, IReadOnlyList<Poste> postes, Color couleur)
        {
            if (gens == null) gens = new GensAPoste(gameObject, ville, ville.reglages.gardes, GensAPoste.AuTour, (h, ou) => { var p = sur[h]; return p.Chemin(math.dot(ou - p.a, p.Sens)); });
            sur.Clear(); foreach (var p in postes) sur.Add(p.homme, p.pan); gens.Placer(postes.Select(p => p.homme).ToList(), (_, graine) => PeupleDeLaCite.VetirAuxMurs(couleur, graine)); gens.Animer(horloge);
        }

        void Update() { if (gens == null) return; horloge += Time.deltaTime; gens.Animer(horloge); }
    }
}
