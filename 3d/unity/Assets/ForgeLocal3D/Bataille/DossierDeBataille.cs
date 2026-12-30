using System;
using System.Threading.Tasks;
using Forge.Interface;
using Forge.Pont;
using UnityEngine;

namespace Forge.Bataille
{
    // Ce que le monde dit avant que le champ ne s'ouvre : la bataille, livrée si elle attendait encore le joueur, sa maison, et les pays et les armes des deux camps.
    public sealed class DossierDeBataille
    {
        static readonly TimeSpan DELAI = TimeSpan.FromSeconds(30); const string SANS_NOM = "Un pays sans nom";
        public BatailleLue Bataille; public string Maison, Absence; public TerresDeLaCarte Terres; public ArmesLues Armes;
        public static DossierDeBataille Manque(string absence) => new DossierDeBataille { Absence = absence };

        // Hors du fil principal.
        public static DossierDeBataille Lire(int port, long bataille)
        {
            var terres = Task.Run(() => { using (var c = new ClientGuerre(port, DELAI)) return c.LireTerres(); }); var armes = Task.Run(() => { using (var c = new ClientArmes(port, DELAI)) return c.Lire(); });
            Lecture<MondeAvecMaisonLu> monde; using (var c = new ClientMonde(port, DELAI)) monde = c.LireAvecMaison(); if (!monde.Presente) return Manque(monde.Absence); string maison = monde.Donnees.MaisonDuJoueur;
            using (var c = new ClientBataille(port, DELAI))
            {
                var lue = c.Lire(bataille); if (!lue.Presente) return Manque(lue.Absence); var b = lue.Donnees;
                if (b.Etat == BatailleLue.RENCONTRE && maison != null && b.CampDe(maison) != null)
                {
                    using (var i = new ClientIntention(port, DELAI)) { var recu = i.Deposer(IntentionsDeBataille.Livrer(maison, bataille)); if (!recu.Acceptee) return Manque(recu.Presente ? recu.Erreur : recu.Absence); }
                    lue = c.Lire(bataille); if (!lue.Presente) return Manque(lue.Absence); b = lue.Donnees;
                }
                if (b.Etat == BatailleLue.RENCONTRE || b.Deroulement.Count == 0) return Manque("bataille : elle n'est pas engagée");
                return new DossierDeBataille { Bataille = b, Maison = maison, Terres = terres.Result.Presente ? terres.Result.Donnees : null, Armes = armes.Result.Presente ? armes.Result.Donnees : null };
            }
        }

        public string Pays(int camp) => CarteDeLaGuerre.PaysDeLaMaison(Terres, Bataille.Camps[camp].Maison);
        public string Nom(int camp) => Terres?.NomDuPays(Pays(camp)) ?? SANS_NOM;
        public Color Couleur(int camp) => CabinetDeCarte.Couleurs?.Couleur(Pays(camp)) ?? CouleursDesPays.Repli(Pays(camp));
        // Les livrées des deux camps ; celui du joueur garde la sienne.
        public Livree[] Livrees(int camp)
        {
            var l = new[] { HabitsDeBataille.Du(Armes, Pays(0), Couleur(0)), HabitsDeBataille.Du(Armes, Pays(1), Couleur(1)) }; if (camp == 1) HabitsDeBataille.Distinguer(l[1], ref l[0]); else HabitsDeBataille.Distinguer(l[0], ref l[1]); return l;
        }
    }
}
