using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using Forge.Montagne;
using Forge.Pont;
using Unity.Collections;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Bataille
{
    // Une ville où l'on se bat. Celle que le jeu dessine est la cité elle-même, telle que le monde la sert ce jour-là, avec ses murs, ses portes, ses maisons et ses rues ; une autre se compose de ce
    // que la bataille en dit (`SiteCompose`). Ses habitants se cachent. Ce qu'un assaut en abat reste à terre au même endroit dans la ville du lendemain : le monde le lui dira.
    public sealed class CiteAssaillie : DecorDeBataille
    {
        const float MAILLE_DES_TOITS = 1, HORS_LES_MURS = 60;  // une altitude de toit par mètre, dans la ville et un peu au-delà
        CiteDeMontagne cite; VilleDeMontagne ville; PlaceAssaillie lue; PanDeMur[] pans; PorteDeMur[] portes; NativeArray<float> hauteurs; float2 coin; float maille; int cote; float[] toits; float2 coinDesToits; int coteDesToits; Texture2D alentours;
        public CiteDeMontagne Cite => cite; public override SiegeDevantLaCite Siege => cite != null ? cite.Siege : null;

        public override Relief Relief => new Relief { hauteurs = hauteurs, coin = coin, maille = maille, cote = cote };
        public override float Hauteur(float x, float z) => cite.Sol(x, z);
        public override float Faite(float x, float z) { int i = (int)((x - coinDesToits.x) / MAILLE_DES_TOITS), j = (int)((z - coinDesToits.y) / MAILLE_DES_TOITS); float sol = Hauteur(x, z); return i < 0 || j < 0 || i >= coteDesToits || j >= coteDesToits ? sol : math.max(sol, toits[j * coteDesToits + i]); }

        public override IEnumerator Batir(VilleDeMontagne ville, BatailleLue b, int port)
        {
            Ville = this.ville = ville; Pret = false; lue = b.Champ.Place;
            if (lue.Dessinee) cite = CiteDeMontagne.PourUnAssaut(ville, port, b.CellId);
            else
            {
                // Ses alentours sont à la place, pas à la bataille : un second assaut les retrouve.
                alentours = Alentours.Image(b.Champ.Relief, (int)b.CellId, 0, ville.reglages.lointain); yield return null; var s = new SiteCompose(b, alentours); yield return null; cite = CiteDeMontagne.PourUnAssaut(ville, s.Site, s.Plan, s.Cite, s.Cadrage);
            }
            cite.Assiegeant = new Assiegeant { maison = b.Camps[0].Maison, camp = b.Moyens.Camp, hommes = b.Camps[0].Hommes, machines = b.Moyens.Machines.Length, couleur = Assaillant };
            while (!cite.Posee) { if (cite.Absence != null) { Absence = cite.Absence; yield break; } yield return null; }
            var t = cite.Terrain; hauteurs = new NativeArray<float>(t.hauteurs, Allocator.Persistent); coin = t.coin; cote = t.cote; maille = t.largeur / t.cote; pans = Enumerable.Range(0, lue.Pans.Length).Select(cite.PanDeVille).ToArray(); portes = Enumerable.Range(0, lue.Portes.Length).Select(cite.PorteDeVille).ToArray(); Accorder();
            Saison = TerrainDeBataille.SaisonDuChamp(b.Date.JourDeLAnnee, b.Champ.Sol); ville.Ambiance.Appliquer(Saison); Couvrir(); yield return null; Pret = true;
        }

        // Les murs qu'on voit sont ceux où le monde fait se battre : même rang, même place.
        void Accorder()
        {
            for (int k = 0; k < pans.Length; k++) if (pans[k] != null && (math.distance(pans[k].a, (float2)lue.Pans[k].A) > 0.6f || math.distance(pans[k].b, (float2)lue.Pans[k].B) > 0.6f)) throw new InvalidOperationException("le pan " + k + " n'est pas où le monde le dit : " + pans[k].a + " au lieu de " + lue.Pans[k].A);
            for (int k = 0; k < portes.Length; k++) if (portes[k] == null) throw new InvalidOperationException("la porte " + k + " du monde, « " + lue.Portes[k].Nom + " », n'est pas dressée"); if (cite.NombreDePortes != portes.Length) throw new InvalidOperationException(cite.NombreDePortes + " portes dressées, " + portes.Length + " au monde");
        }

        // Le plus haut de ce qui se dresse sur chaque mètre du bourg : l'œil passe au-dessus.
        void Couvrir()
        {
            float2 bas = float.MaxValue, haut = float.MinValue; foreach (var p in lue.Contour) { bas = math.min(bas, p); haut = math.max(haut, p); } coteDesToits = (int)math.ceil((math.cmax(haut - bas) + 2 * HORS_LES_MURS) / MAILLE_DES_TOITS); toits = new float[coteDesToits * coteDesToits]; coinDesToits = (bas + haut) / 2 - coteDesToits * MAILLE_DES_TOITS / 2;
            foreach (var b in cite.Relever().batis)
            {
                float4 e = b.maison.emprise; var m = Emprise.De(new float2(b.ou.x, b.ou.z), b.lacet, new float2(e.x * b.etire, e.y), new float2(e.z * b.etire, e.w)); float faite = b.ou.y + b.maison.hauteurDuFaite; float2 min = float.MaxValue, max = float.MinValue; foreach (var q in new[] { m.bornes.xy, m.bornes.zy, m.bornes.xw, m.bornes.zw }) { float2 p = m.Ou(q.x, q.y); min = math.min(min, p); max = math.max(max, p); }
                int2 a = math.clamp((int2)math.floor((min - coinDesToits) / MAILLE_DES_TOITS), 0, coteDesToits - 1), z = math.clamp((int2)math.ceil((max - coinDesToits) / MAILLE_DES_TOITS), 0, coteDesToits - 1);
                for (int j = a.y; j <= z.y; j++) for (int i = a.x; i <= z.x; i++) if (m.Distance(coinDesToits + (new float2(i, j) + 0.5f) * MAILLE_DES_TOITS) < 0.7f) toits[j * coteDesToits + i] = math.max(toits[j * coteDesToits + i], faite);
            }
        }

        // Tout ce qui arrête un homme : les maisons et leurs marches, les murs et les vantaux clos, les objets de la rue.
        IEnumerable<Emprise> Obstacles()
        {
            var r = cite.Relever(); foreach (var b in r.batis) foreach (var e in VoiesDeLaCite.Arrets(r.kit, b.maison, new float2(b.ou.x, b.ou.z), b.lacet, b.etire)) yield return e;
            foreach (var d in r.details) if (!d.mural && Arret(r.kit, d.piece, d.ou, d.cap, d.taille) is Emprise e) yield return e;
        }
        // Chez l'assiégeant : ses tentes, ses chariots, ses palissades et la terrasse de ses machines.
        IEnumerable<Emprise> Camp()
        {
            if (cite.Siege == null) yield break; var kit = ville.Kit; var plan = cite.Siege.Plan; foreach (var d in plan.Tentes.Concat(plan.Objets)) if (Arret(kit, d.piece, d.ou, d.cap, d.taille) is Emprise e) yield return e; foreach (var m in plan.Engins) if (Arret(kit, "terre_plein", m.ou, m.cap, 1) is Emprise e) yield return e;
        }
        // La place qu'une pièce tient au sol ; rien quand un soldat l'enjambe ou la foule : il passe dans les fèves comme dans la vigne.
        static readonly string[] FOULEES = { "planche_", "vigne", "carre_de_simples", "rosiers" };
        public static Emprise? Arret(KitCharge kit, string piece, float3 ou, float cap, float taille) { var p = kit.Piece(kit.Rang(piece)); if (taille <= 0) taille = 1; if (p.haut.y * taille <= 0.35f) return null; foreach (string f in FOULEES) if (piece.StartsWith(f, StringComparison.Ordinal)) return null; return Emprise.De(ou.xz, cap, new float2(p.bas.x, p.bas.z) * taille, new float2(p.haut.x, p.haut.z) * taille); }

        public override PanDeMur Pan(int rang) => pans[rang];

        static double Reste(EtatDePlace etat, bool pan, int rang) { double r = 1; foreach (var d in etat.Degats) if (d.EstUnPan == pan && d.Rang == rang) r = math.min(r, d.Reste); return r; }
        static EtatDePorte Porte(EtatDePlace etat, int rang) => Reste(etat, false, rang) <= 0 ? EtatDePorte.Brisee : Array.IndexOf(etat.Ouvertes, rang) >= 0 ? EtatDePorte.Ouverte : EtatDePorte.Close;

        public override void Reprendre(EtatDePlace etat, IEnumerable<int> brulees)
        {
            for (int k = 0; k < pans.Length; k++) if (pans[k] != null) { double reste = Reste(etat, true, k); cite.Percer(pans[k], reste <= 0); cite.Entamer(pans[k], reste); } for (int k = 0; k < portes.Length; k++) cite.Regler(k, Porte(etat, k)); foreach (int lot in brulees) cite.Embraser(lot, true);
            Place?.Dispose(); Place = new PlaceDeCombat(lue, pans, portes, Obstacles, cite.Sol, LieuxDeLaCite.Ponts(cite.Site), Camp());
        }

        public override void Abimer(EtatDePlace etat, IEnumerable<int> brulees)
        {
            for (int k = 0; k < pans.Length; k++) if (pans[k] != null && !pans[k].Perce && Reste(etat, true, k) <= 0) { cite.Percer(pans[k], true); Place.Percer(k); Tombe(pans[k]); } else if (pans[k] != null) cite.Entamer(pans[k], Reste(etat, true, k));
            for (int k = 0; k < portes.Length; k++) if (cite.Regler(k, Porte(etat, k))) Place.Tourner(k); foreach (int lot in brulees) cite.Embraser(lot, false);
        }

        void OnDestroy() { Place?.Dispose(); Place = null; if (hauteurs.IsCreated) hauteurs.Dispose(); if (alentours != null) Destroy(alentours); }
    }
}
