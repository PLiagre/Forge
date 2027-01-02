using System;
using System.Collections.Generic;
using System.Linq;
using Unity.Mathematics;
using Random = Unity.Mathematics.Random;

namespace Forge.Montagne
{
    // Ceux qui font vivre la rue sans y tenir boutique : les paysannes qui vendent à même le sol, le guet aux portes, les dames et les frères en
    // ville, les farceurs et leur public, et tous ceux qui bêchent, étendent, fendent et nourrissent dans les jardins et les cours. Le monde ne les compte pas : ce sont des gens de ses
    // foyers, chacun avec son logis et son métier, à ce que chacun fait de ses heures.
    public sealed partial class PeupleDeLaCite
    {
        // Des femmes et des vieux des faubourgs, un panier au bras ; l'étalage de qui n'est pas venu reste sans personne.
        void Maraichers()
        {
            int places = (int)math.round(lieux.Etalages.Count * (1 - 0.6f * Faim)); var eux = new Queue<Foyer>(foyers.Where(f => f.metier == PAYSANS && lieux.Classe(f.lot) == PAYSANS).OrderBy(f => Hash(f.lot, f.rang, 61)));
            foreach (var h in lieux.Etalages.OrderBy(h => Hash((int)(h.ou.x * 10), (int)(h.ou.z * 10), 62)))
            {
                if (places <= 0) return;
                for (int essai = 0; essai < 8 && eux.Count > 0; essai++)
                {
                    var f = eux.Dequeue(); var r = Tirage(f, 63); int membre = r.NextFloat() < 0.35f && !f.pris[4] && Ancien(f) ? 4 : !f.pris[1] ? 1 : -1; if (membre < 0) continue;
                    var p = Naitre(f, membre); p.poste = "étalage"; var j = new Journal(this, p); if (Etaler(j, h, ref r)) { j.Clore(); places--; break; } f.pris[membre] = false;
                }
            }
        }

        internal const string GUET = "guet", SERVICE = "service"; // de garde à une porte ; au service d'une maison noble

        // Les habitants gardent leurs portes à tour de rôle : à chacune deux hommes du voisinage, l'un devant, l'autre derrière, relevés à midi.
        void Guet()
        {
            foreach (var h in lieux.Guets)
                foreach (var (de, a) in new[] { (6.25f, 12.3f), (12.4f, 18.9f) })
                {
                    var r = new Random(Hash((int)(h.ou.x * 10), (int)(h.ou.z * 10), 72 + (int)de));
                    foreach (var f in foyers.Where(f => f.metier == PAYSANS && f.atelier < 0 && !f.Oisif && !f.pris[0]).OrderBy(f => math.distancesq(f.porte, h.abord)).ThenBy(f => f.lot).ThenBy(f => f.rang).Take(8).ToList())
                    {
                        var p = Naitre(f, 0, null, true); p.corps = SOLDAT; p.poste = GUET; Armer(p, ref r); var j = new Journal(this, p); if (Veiller(j, h, A(de) + r.NextFloat(0, 25), A(a) - r.NextFloat(0, 8), ref r)) { j.Clore(); break; } f.pris[0] = false;
                    }
                }
        }
        // De sa porte à son poste ; il y regarde d'un côté puis de l'autre, et dit un mot à qui passe.
        bool Veiller(Journal j, Halte h, float arrive, float jusqu, ref Random r)
        {
            var c = chemins.Depuis(j.p.lot, h); if (c == null) return false; float va = j.Duree(c, MARCHE.geste), depart = math.max(A(6.02f), arrive - va); arrive = depart + va; if (arrive > jusqu - 200 || jusqu + va > JOUR - 5 || !Prendre(h, arrive, jusqu)) return false;
            string dit = "Garde la " + char.ToLowerInvariant(h.nom[0]) + h.nom.Substring(1); j.Attendre(depart); j.Marcher(c, false, new Acte("marche", null, "Va prendre sa garde"), true);
            while (j.t < jusqu - 1) { j.Tenir(h, math.min(jusqu - j.t, r.NextFloat(18, 60)), new Acte("debout", null, dit), false, false, r.NextFloat(-0.7f, 0.7f)); if (j.t < jusqu - 1 && r.NextFloat() < 0.4f) j.Tenir(h, math.min(jusqu - j.t, r.NextFloat(6, 14)), new Acte("parler", null, dit), false, false, r.NextFloat(-0.5f, 0.5f)); }
            j.Marcher(c, true, new Acte("marche", null, "Rentre de sa garde"), false, true); j.Rentrer(); return true;
        }

        // Une dame sort les mains vides : à la messe, chez le marchand, à l'étal du drapier ; sa servante porte le reste.
        void Dames()
        {
            float part = froid ? 0.35f : 0.55f; foreach (var f in foyers.Where(f => f.noble && !f.pris[1]).ToList())
            {
                var r = Tirage(f, 73); if (r.NextFloat() >= part) continue; var p = Naitre(f, 1); var j = new Journal(this, p); if (r.NextFloat() < 0.4f) Prier(j, A(r.NextBool() ? 6.1f : 11.3f), f.porte, ref r);
                float depart = A(Entre(ref r, 7.5f, 16.5f)); if (r.NextFloat() < 0.5f) Acheter(j, depart, ref r, true); else Proche(j, depart, boutiques, f.porte, 9, r.NextFloat(40, 110), new Acte("marche", null, "Va à la boutique"), new Acte("parler", null, "Choisit une étoffe"), RENTRE, ref r);
                if (j.Sorti) j.Clore(); else f.pris[1] = false;
            }
        }

        // Les frères disent l'office, puis quêtent leur pain de boutique en boutique.
        void Freres()
        {
            foreach (var f in foyers.Where(f => f.freres).ToList()) foreach (int membre in new[] { 0, 2 })
            {
                var r = Tirage(f, 74 + membre); if (f.pris[membre] || r.NextFloat() < 0.35f) continue; var p = Naitre(f, membre); p.poste = "quête"; var j = new Journal(this, p); if (r.NextFloat() < 0.5f) Prier(j, A(r.NextBool() ? 6.1f : 11.3f), f.porte, ref r);
                Proche(j, A(Entre(ref r, 7.5f, 16.5f)), boutiques, f.porte, 9, r.NextFloat(40, 110), new Acte("panier", "panier", "Va quêter son pain"), new Acte("parler", "panier", "Quête son pain"), new Acte("panier", "panier plein", "Rapporte sa quête"), ref r); if (j.Sorti) j.Clore(); else f.pris[membre] = false;
            }
        }

        // Les hommes que rien n'occupe ce jour-là, plus nombreux quand la terre dort : au marché, devant une boutique, un sac sur l'épaule
        // au retour ; un gentilhomme, souvent, et les mains vides. Une ville qui a faim n'a plus grand-chose à y chercher.
        void Flaneurs()
        {
            float part = (froid ? 0.14f : 0.09f) * (1 - 0.6f * Faim);
            foreach (var f in foyers.Where(f => !f.pris[0]).OrderBy(f => Hash(f.lot, f.rang, 64)).ToList())
            {
                var r = Tirage(f, 68); if (r.NextFloat() >= (f.noble ? 4 : 1) * part) continue; var p = Naitre(f, 0); var j = new Journal(this, p); float depart = A(Entre(ref r, 6.8f, 16.4f));
                if (r.NextFloat() < 0.7f) Acheter(j, depart, ref r, true); if (!j.Sorti) Proche(j, depart, boutiques, f.porte, 9, r.NextFloat(25, 80), Pas(ref r, "Va à la boutique"), new Acte("parler", null, "Marchande à la boutique"), r.NextFloat() < 0.35f && !f.Oisif ? new Acte("porter", "sac", "Revient de la boutique") : RENTRE, ref r);
                if (j.Sorti) j.Clore(); else f.pris[0] = false;
            }
        }

        // ---------- Les tréteaux ----------

        // La farce se joue le matin et l'après-midi, une seule fois par grand froid, au plus chaud du jour ; jamais dans une ville qui a faim.
        void Farceurs()
        {
            if (lieux.Planches.Count == 0 || Faim > 0.3f) return; var r = new Random(Hash(lieux.Planches.Count, lieux.Public.Count, 66)); var heures = froid ? new[] { (10.6f, 13f) } : new[] { (9.4f, 11.6f), (14.2f, 16.6f) };
            var troupe = new List<(Journal j, Chemin c, Halte h)>();
            foreach (var h in lieux.Planches) foreach (var f in Voisins(h.abord, 2).Take(6)) { var p = Naitre(f, 2, false); p.poste = "planches"; Costumer(p, troupe.Count); var j = new Journal(this, p); var c = chemins.Depuis(f.lot, h); if (c == null) { f.pris[2] = false; continue; } troupe.Add((j, c, h)); break; }
            if (troupe.Count < 2) { foreach (var (j, _, _) in troupe) maisons[j.p.lot][j.p.foyer].pris[2] = false; return; }
            foreach (var (de, a) in heures)
            {
                // L'un après l'autre à l'escabeau ; puis chacun sa réplique, et les autres l'écoutent.
                float debut = A(de), fin = A(a); for (int k = 0; k < troupe.Count; k++) { var (j, c, h) = troupe[k]; j.Attendre(debut - 12 + 7 * k - j.Duree(c, "marche")); j.Marcher(c, false, new Acte("marche", null, "Va jouer la farce"), true); j.Tenir(h, 0, POSE); }
                float t = math.max(debut + 14, troupe.Max(q => q.j.t) + 2); for (int tour = r.NextInt(troupe.Count); t < fin; tour += r.NextInt(1, troupe.Count))
                {
                    float dure = r.NextFloat(4, 11); int parle = tour % troupe.Count;
                    for (int k = 0; k < troupe.Count; k++) { var (j, _, h) = troupe[k]; j.Attendre(t); float tourne = r.NextFloat(-0.5f, 0.5f); j.Tenir(h, 0, new Acte(k == parle ? REPLIQUES[r.NextInt(REPLIQUES.Length)] : r.NextFloat() < 0.25f ? "parler" : "debout", null, "Joue une farce sur les tréteaux"), false, false, tourne); }
                    t += dure;
                }
                for (int k = 0; k < troupe.Count; k++) { var (j, c, _) = troupe[k]; j.Attendre(fin + 6 * k); j.Marcher(c, true, RENTRE, false, true); j.Rentrer(); }
                Attrouper(debut, fin, ref r);
            }
            foreach (var (j, _, _) in troupe) j.Clore();
        }
        static readonly string[] REPLIQUES = { "vendre", "parler", "vendre", "parler", "prier" };

        // Les curieux arrivent un à un, restent un moment, et d'autres prennent leur place. Les petits se glissent devant.
        void Attrouper(float debut, float fin, ref Random r)
        {
            foreach (var h in lieux.Public)
                for (float t = debut + r.NextFloat(-20, 90); t < fin - 50;)
                {
                    float reste = math.min(fin + r.NextFloat(0, 18) - t, r.NextFloat(90, 260)); int voulu = h.lot == 0 && r.NextFloat() < 0.75f ? 3 : r.NextFloat() < 0.5f ? 2 : 4; bool venu = false;
                    foreach (int membre in new[] { voulu, 2, 0 }) { foreach (var f in Voisins(h.abord, membre, membre == 4 ? Ancien : (Func<Foyer, bool>)null).Take(3)) { var j = new Journal(this, Naitre(f, membre)); var c = chemins.Depuis(f.lot, h); if (c != null && Aller(j, t - j.Duree(c, "marche"), h, reste, new Acte("marche", null, "Va voir les tréteaux"), new Acte(r.NextFloat() < 0.2f ? "parler" : "debout", null, "Regarde la farce"), RENTRE)) { j.Clore(); venu = true; break; } f.pris[membre] = false; } if (venu) break; }
                    t += venu ? reste + r.NextFloat(6, 40) : 60;
                }
        }

        // ---------- Les jardins et les cours ----------

        // Chacun chez soi ou chez son voisin, une matinée ou une après-midi, à ce que cette cour demande. L'hiver, la terre attend.
        void Besogneux()
        {
            foreach (var h in lieux.Besognes)
            {
                var tache = lieux.Tache(h); var r = new Random(Hash((int)(h.ou.x * 10), (int)(h.ou.z * 10), 67)); float part = (tache.dehors ? froid ? 0.25f : 0.85f : 0.8f) * (1 - 0.4f * Faim);
                foreach (var (de, a) in new[] { (7.2f, 11.9f), (13f, 17.6f) })
                {
                    if (r.NextFloat() > part) continue; bool venu = false; float depart = A(r.NextFloat(de, de + 1.8f)), jusqu = math.min(A(a) - r.NextFloat(0, 60), depart + r.NextFloat(380, 900));
                    foreach (int membre in (tache.metier == null ? new[] { tache.membre, tache.membre == 0 ? 2 : 1 } : new[] { tache.membre, 2, 0, 1, 4 }).Distinct()) // l'atelier a déjà pris les bras qu'il lui faut
                    {
                        foreach (var f in Voisins(h.abord, membre, f => (tache.metier == null || f.metier == tache.metier && f.arret == null) && (membre != 4 || Ancien(f)), tache.loin ? METIER : VOISINAGE).Take(4)) { var p = Naitre(f, membre, null, true); p.poste = "cour"; var j = new Journal(this, p); if (Besogner(j, depart, h, jusqu, tache, ref r)) { j.Clore(); venu = true; break; } f.pris[membre] = false; }
                        if (venu) break;
                    }
                }
            }
        }
        // De sa porte à son ouvrage ; il s'y arrête de temps en temps pour souffler.
        bool Besogner(Journal j, float depart, Halte h, float jusqu, Tache tache, ref Random r)
        {
            var c = chemins.Depuis(j.p.lot, h); if (c == null) return false; bool houe = tache.charge == "houe"; Acte va = houe ? new Acte("outil", "houe à l'épaule", "Va à son ouvrage") : new Acte("marche", null, "Va à son ouvrage"); float arrive = depart + j.Duree(c, va.geste); if (arrive > jusqu - 60 || !Prendre(h, arrive, jusqu)) return false;
            j.Attendre(depart); j.Marcher(c, false, va, true); while (j.t < jusqu - 1) { j.Tenir(h, math.min(jusqu - j.t, r.NextFloat(30, 80)), new Acte(tache.geste, tache.charge, tache.dit), false, false, r.NextFloat(-0.15f, 0.15f)); if (j.t < jusqu - 1) j.Tenir(h, math.min(jusqu - j.t, r.NextFloat(4, 10)), POSE); }
            j.Marcher(c, true, houe ? new Acte("outil", "houe à l'épaule", "Rentre chez soi") : RENTRE, false, true); j.Rentrer(); return true;
        }
    }
}
