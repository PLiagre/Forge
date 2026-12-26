using System.Collections.Generic;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Montagne
{
    // Les puits creusés depuis 1400 : celui qu'on creuse, sa margelle qui monte, et ceux où l'on boit. Lesquels : le monde le dit.
    public sealed partial class CiteDeMontagne
    {
        const float RETRAIT = 1.5f; // de la façade du lot au milieu de son puits : la rue reste libre
        readonly Dictionary<int, Batiment> creuses = new Dictionary<int, Batiment>(); // par rang de lot

        // Le puits d'un lot : au milieu de sa façade, juste en retrait de la rue.
        public static OuvrageDuSite PuitsDuLot(LotDuSite l) => new OuvrageDuSite { Sorte = ClientCite.PUITS, Nom = "Puits neuf " + l.Rang, Milieu = (l.A + l.B) / 2 + l.VersLeFond * RETRAIT, Cap = Lacet(P(l.Vers)) };
        // Ce que foulent ceux qui le creusent.
        public static ReliefDuSite.Aire AireDUnPuits(LotDuSite l) { float2 u = P(l.Vers), v = P(l.VersLeFond), m = P(PuitsDuLot(l).Milieu); return new ReliefDuSite.Aire { coin = m - u * 4 - v * 3, sens = u, largeur = 8, fond = 8, passage = 0.7f }; }

        // La margelle sort de terre quand on creuse, puis les poteaux et le petit toit.
        void LeverUnPuits(Ouvert o)
        {
            var c = PuitsDuLot(Site.Lots[o.lu.Lot]); var p = ville.Kit.Piece(ville.Kit.Rang(c.Sorte)); var ou = new Vector3(c.Milieu.x, Sol(P(c.Milieu)), c.Milieu.y); float haut = p.haut.y;
            var b = ville.Elever(Ouvrages.Seul(ville.Kit, c.Sorte, Graine(o.lu.Lot, 71), new float4(p.bas.x, p.bas.z, p.haut.x, p.haut.z), haut), float4.zero, ou, c.Cap, "Puits " + o.lu.Lot, true);
            Montant(o, b, q => Egale(q[FONDATIONS] > 0 ? math.lerp(ou.y - 0.3f, ou.y + haut + 0.1f, q[FONDATIONS]) : RIEN)); o.murs.Add(b);
        }

        // Ceux où l'on boit déjà.
        void PoserLesPuits()
        {
            foreach (int lot in Etat.Puits)
            {
                if (creuses.ContainsKey(lot)) continue; var c = PuitsDuLot(Site.Lots[lot]); var b = ville.Disposer(c.Sorte, new Vector3(c.Milieu.x, Sol(P(c.Milieu)), c.Milieu.y), c.Cap, Graine(lot, 71) % 7); b.ouvrage = ClientCite.MAISON; b.lot = lot; creuses[lot] = b;
            }
        }
        IEnumerable<OuvrageDuSite> Creuses() { foreach (int lot in creuses.Keys) yield return PuitsDuLot(Site.Lots[lot]); }
    }
}
