using System;
using System.Collections.Generic;
using System.Linq;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Montagne
{
    // Qui assiège une place, tel que le monde le dit : sa maison, le rang du pan devant lequel il campe, ses hommes et ses machines ; et la couleur que porte son pays.
    public sealed class Assiegeant { public string maison; public int camp, hommes, machines; public Color couleur; }

    // Quand frappent les pierres d'un siège : celle de la première machine à `premiere` secondes, puis toutes les `tour` ; celle de chaque autre, `ecart` secondes avant sa voisine.
    public struct Cadence
    {
        public double premiere; public float tour, ecart;
        // Les secondes passées, à cet instant, depuis la détente du premier tir de cette machine ; `vole` : ce que sa pierre met à arriver.
        public double Depuis(int machine, double temps, float vole) => temps - premiere + machine * (double)ecart + vole + TirDeTrebuchet.Part;
    }

    // Ce qui bouge chez l'assiégeant : ses trébuchets tirent chacun à son tour, la pierre vole jusqu'au mur, quatre hommes ramènent la verge ; au camp, on cuit, on cause et l'on porte.
    // Le monde dit combien de machines tirent, sur quel pan et à quel rythme. Une bataille y donne l'heure ; la ville qu'on visite suit la sienne.
    public sealed class SiegeDevantLaCite : MonoBehaviour
    {
        const float MARCHEPIED = 0.9f; static readonly float4 PLATEFORME = new float4(-3.9f, -5.8f, 3.9f, 6.9f); // ce qu'il faut pour monter sur le terre-plein d'une machine ; son dessus : x0, z0, x1, z1
        const float CREUX = 3.3f;                                              // la hauteur d'un terre-plein : deux s'empilent là où la pente creuse davantage
        const float AU_REPOS = 1e6f, VISE = 5, LARGE = 4.6f, HAUT = 2.1f;      // où une pierre frappe : tant au-dessus du pied du mur, à tant près le long de lui et en hauteur
        static readonly float3 TREUIL = new float3(0, 1.12f, 3.24f), ANNEAU = new float3(0, -0.2f, 7.2f); // d'où à où va la corde : le tambour, dans le repère du bâti ; l'anneau, dans celui de la verge

        sealed class Machine
        {
            public PlanDuSiege.Engin e; public Transform racine, verge, fronde, corde, pierre; public float3 but, sens, depart; public float vole; public bool visee, muette = true;
            public int tir, dernier = int.MaxValue, frappe = int.MinValue, parti = int.MinValue; public float depuis = AU_REPOS; public double decale; // son tir en cours, et depuis quand il est parti ; de combien son tour s'écarte de la cadence
        }

        public PlanDuSiege Plan { get; private set; }
        public Cadence Cadence = new Cadence { premiere = 60, tour = 150, ecart = 75 };
        public bool Menee;                                                     // une bataille donne l'heure par `Montrer`
        public Action<Vector3, Vector3> Coup = (_, __) => { };                 // une pierre frappe le mur : où, et vers où en rejaillissent les éclats
        public Action<Vector3> Depart = _ => { };                              // un bras s'abat : où
        public int Machines => machines.Count;
        public int EnVol { get { int n = 0; foreach (var m in machines) if (m.visee && m.depuis > TirDeTrebuchet.Part && m.depuis < TirDeTrebuchet.Part + m.vole) n++; return n; } }

        VilleDeMontagne ville; readonly List<Machine> machines = new List<Machine>(); readonly List<Batiment> terrePleins = new List<Batiment>(); GensAPoste gens; Fumees feux; double horloge; float dernierTour;

        // Dresse les machines et les gens de ce plan. Les tentes et les bagages sont de la ville : ils ne bougent pas.
        public void Dresser(VilleDeMontagne ville, PlanDuSiege plan, Color couleur)
        {
            this.ville = ville; Plan = plan; var anciennes = machines.ToList(); machines.Clear();
            foreach (var e in plan.Engins)
            {
                // Une machine qui n'a pas bougé garde son geste.
                var m = anciennes.Find(x => math.all(x.e.ou == e.ou)); if (m != null) { anciennes.Remove(m); machines.Add(m); continue; } uint graine = (uint)machines.Count + 1; m = new Machine { e = e, racine = new GameObject("Trébuchet " + graine).transform }; m.racine.SetParent(transform, false); m.racine.gameObject.layer = gameObject.layer; m.racine.SetPositionAndRotation(e.ou, Quaternion.Euler(0, e.cap, 0));
                ville.Mouvoir("trebuchet_bati", m.racine, graine).SetLocalPositionAndRotation(Vector3.zero, Quaternion.identity); m.verge = ville.Mouvoir("trebuchet_verge", m.racine, graine); m.fronde = ville.Mouvoir("trebuchet_fronde", m.racine, graine); m.corde = ville.Mouvoir("corde_tendue", m.racine, graine); m.pierre = ville.Mouvoir("boulet", transform, graine); m.pierre.GetComponent<LODGroup>().size *= 7; machines.Add(m); // on suit la pierre des yeux jusqu'au mur
                for (float y = 0; y < math.max(0.1f, e.creux - 0.1f); y += CREUX) { var t = ville.Disposer("terre_plein", e.ou - new float3(0, y, 0), e.cap, graine); t.passager = true; terrePleins.Add(t); }
            }
            foreach (var m in anciennes) { Destroy(m.racine.gameObject); Destroy(m.pierre.gameObject); foreach (var t in terrePleins.Where(t => math.distance(((float3)t.objet.transform.position).xz, m.e.ou.xz) < 0.1f).ToList()) { ville.Retirer(t); terrePleins.Remove(t); } }

            if (gens == null) gens = new GensAPoste(gameObject, ville, ville.reglages.corps, Moment, (h, ou) => h.engin >= 0 ? Hauteur(machines[h.engin].e, ou) : ville.Sol.Hauteur(ou.x, ou.y)); gens.Placer(plan.Gens, (corps, graine) => PeupleDeLaCite.VetirAuCamp(corps, couleur, graine));
            if (feux == null) feux = gameObject.AddComponent<Fumees>(); var foyers = plan.Feux.ConvertAll(f => (Vector3)f); feux.Poser(ville.reglages, foyers, foyers); Montrer(horloge, 0);
        }

        // Une machine bat ce mur, au milieu de ce que la brèche emportera ; `sens` : le long de lui. `dernier` : le rang de son dernier tir, ou le plus grand entier tant qu'on ne le sait pas.
        public void Viser(int machine, float3 pied, float2 sens, int dernier = int.MaxValue)
        {
            var m = machines[machine]; float3 but = pied + new float3(0, VISE, 0);
            // Elle s'était tue : son tour reprend au treuil, là où est son bras.
            if (!Menee && m.visee && m.dernier != int.MaxValue && dernier == int.MaxValue) { m.decale = 0; m.decale = Depuis(m, machine, horloge) - TirDeTrebuchet.BALANCE; m.parti = m.frappe = int.MinValue; }
            m.dernier = dernier; if (m.visee && math.distance(m.but, but) < 0.05f) return;
            m.but = but; m.sens = new float3(sens.x, 0, sens.y); m.visee = true; float2 vers = math.normalize(but.xz - m.e.ou.xz); m.e.cap = PlanDuSiege.Face(vers); m.racine.rotation = Quaternion.Euler(0, m.e.cap, 0); m.depart = m.e.Au(0, TirDeTrebuchet.AXE + TirDeTrebuchet.OuIlPart.y, -TirDeTrebuchet.OuIlPart.x); m.vole = TirDeTrebuchet.Vol(m.depart, but).duree;
        }
        // Plus rien à battre : ce que le treuil a bandé part encore, puis elle reste debout.
        public void Taire(int machine) { var m = machines[machine]; if (m.visee && m.dernier == int.MaxValue) m.dernier = m.tir + (m.depuis > TirDeTrebuchet.BALANCE ? 1 : 0); }

        void Update() { if (Menee || Plan == null) return; horloge += Time.deltaTime; Montrer(horloge, Time.deltaTime); }

        // Les machines et leurs gens à cet instant, `duree` secondes après la dernière image ; 0 quand on y saute.
        public void Montrer(double temps, float duree) { for (int k = 0; k < machines.Count; k++) Tirer(machines[k], k, temps, duree); gens.Animer(temps); }

        // ---------- Le tir ----------

        // Où frappe sa pierre de ce rang : au hasard dans ce que la brèche emportera, la dernière en plein milieu.
        static float3 But(Machine m, int tir) { if (tir == m.dernier) return m.but; var r = new Unity.Mathematics.Random(math.hash(new int3((int)m.e.ou.x, (int)m.e.ou.z, tir)) | 1); return m.but + m.sens * r.NextFloat(-LARGE, LARGE) + new float3(0, r.NextFloat(-HAUT, HAUT), 0); }

        // Les secondes passées depuis le départ de sa pierre de rang zéro.
        double Depuis(Machine m, int rang, double temps) => Cadence.Depuis(rang, temps, m.vole) - m.decale;

        void Tirer(Machine m, int rang, double temps, float duree)
        {
            float tour = Cadence.tour; if (m.visee) { double t = Depuis(m, rang, temps); m.tir = (int)math.min(math.floor(t / tour), m.dernier); m.depuis = (float)math.min(AU_REPOS, t - m.tir * (double)tour); m.muette = m.tir >= m.dernier; } int tir = m.tir;
            var p = TirDeTrebuchet.A(m.depuis, tour, m.muette); math.sincos(p.bras, out float s, out float c); float3 bout = new float3(0, TirDeTrebuchet.AXE + TirDeTrebuchet.BRAS * s, TirDeTrebuchet.BRAS * c); quaternion bras = quaternion.RotateX(-p.bras - TirDeTrebuchet.SOUS_L_AXE / TirDeTrebuchet.BRAS);
            m.verge.SetLocalPositionAndRotation(new Vector3(0, TirDeTrebuchet.AXE, 0), bras); m.fronde.SetLocalPositionAndRotation(bout, math.mul(quaternion.RotateX(p.fronde + math.PI / 2), quaternion.RotateZ(0.12f * p.ecart)));
            if (m.corde.gameObject.activeSelf != p.corde) m.corde.gameObject.SetActive(p.corde); if (p.corde) { float3 haut = new float3(0, TirDeTrebuchet.AXE, 0) + math.mul(bras, ANNEAU) - TREUIL; float l = math.length(haut); m.corde.SetLocalPositionAndRotation(TREUIL, Quaternion.FromToRotation(Vector3.up, haut / l)); m.corde.localScale = new Vector3(1, l, 1); }

            // La pierre : couchée dans la poche, puis en l'air, puis en éclats.
            float vole = m.depuis - TirDeTrebuchet.Part; bool enVol = false; float3 ou = default; math.sincos(p.fronde, out float sf, out float cf); if (p.chargee) ou = m.racine.TransformPoint(bout + TirDeTrebuchet.FRONDE * new float3(0, sf, -cf));
            else if (m.visee && vole >= 0)
            {
                float3 but = But(m, tir); var (vitesse, dure) = TirDeTrebuchet.Vol(m.depart, but); enVol = vole < dure; ou = TirDeTrebuchet.EnVol(m.depart, vitesse, vole);
                if (m.parti != tir) { if (duree > 0 && vole < 0.5f + duree) Depart(m.depart); m.parti = tir; } if (!enVol && m.frappe != tir) { if (duree > 0 && vole - dure < 0.5f + duree) Coup(but, -math.normalize(new float3(vitesse.x, 0, vitesse.z))); m.frappe = tir; }
            }
            bool voir = p.chargee || enVol; if (m.pierre.gameObject.activeSelf != voir) m.pierre.gameObject.SetActive(voir); if (voir) m.pierre.SetPositionAndRotation(ou, enVol ? Quaternion.Euler(vole * 140, tir * 47, 0) : m.racine.rotation);
        }

        // ---------- Les gens ----------

        // Qui sert une machine suit son tour ; les autres ont le leur.
        GensAPoste.Moment Moment(PlanDuSiege.Homme h, double temps)
        {
            if (h.engin < 0) return GensAPoste.AuTour(h, temps); var m = machines[h.engin]; return m.muette ? new GensAPoste.Moment { s = math.min(m.depuis, 1e3f), tour = 1e6f, prelude = TirDeTrebuchet.BALANCE } : new GensAPoste.Moment { s = m.depuis, tour = Cadence.tour, prelude = TirDeTrebuchet.BALANCE };
        }
        // Autour d'une machine, on marche sur son terre-plein, ou l'on en descend.
        float Hauteur(in PlanDuSiege.Engin e, float2 p)
        {
            math.sincos(math.radians(e.cap), out float s, out float c); float2 d = p - e.ou.xz, q = new float2(d.x * c - d.y * s, d.x * s + d.y * c); float dehors = math.length(math.max(math.max(PLATEFORME.xy - q, q - PLATEFORME.zw), 0)); return math.lerp(e.ou.y, ville.Sol.Hauteur(p.x, p.y), math.saturate(dehors / MARCHEPIED));
        }

        void OnDestroy() { if (ville != null) foreach (var t in terrePleins) ville.Retirer(t); }
    }
}
