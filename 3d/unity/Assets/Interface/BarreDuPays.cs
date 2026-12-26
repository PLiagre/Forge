using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // La gauche du bandeau : l'écu du pays, à la couleur que la carte lui donne, son nom et sa maison ; puis ce qu'il possède, une icône
    // et un nombre par cellule : le grain de son grenier, les hommes qu'il peut lever, ses trois jauges, ses trois réserves de points.
    // Une cellule n'écrit que son nombre, arrondi comme on le lit ; son infobulle dit d'où il vient et de quel jour il date. La dernière
    // valeur servie pour la maison du joueur reste écrite pendant qu'on relit le monde, pour que la barre ne clignote pas quand le temps
    // file ; une valeur que le monde refuse ou ne sert pas s'écrit « — ». Une classe simple : le cabinet l'appelle à chaque image.
    public sealed class BarreDuPays
    {
        public const string NOM = "Ressources du pays", NOM_DU_PAYS = "Pays du joueur", SOUS_TITRE = "Maison du pays", ECU = "Écu du pays", VALEUR = "Valeur", ABSENTE = "—";
        public const string SANS_PAYS = "Aucun pays choisi", LECTURE = "Lecture du monde…", PANNE = "Le monde ne répond pas", CHOIX_RECU = "Choix reçu", EN_LECTURE = "En attente du monde.";
        public const float X_DU_NOM = 78, LARGEUR_DU_NOM = 256, X_DES_CELLULES = 344, FIN = 1130;
        const float HAUTEUR = SocleInterface.HAUTEUR_DU_BANDEAU, COTE = 38, ECART = 6;
        // Les clés servies par `/pays`, les noms des cellules, leur icône et leur largeur ; un filet sépare les trois groupes.
        static readonly string[] CLES = { "concorde", "renom", "droit", "plume", "sceau", "epee" };
        public static readonly IReadOnlyList<string> CELLULES = new[] { "Grain", "Hommes", "Concorde", "Renom", "Droit", "Plume", "Sceau", "Épée" };
        static readonly string[] ICONES = { "grain", "hommes", "concorde", "renom", "droit", "plume", "sceau", "epee" };
        static readonly float[] LARGEURS = { 126, 112, 82, 88, 88, 88, 88, 88 };
        const int JAUGES = 2; // le rang de la première cellule lue sur `/pays`
        const float ENTRE_GROUPES = 13;
        // Posé à la main : la culture `fr-FR` du système n'écrit pas toujours le même signe moins.
        static readonly NumberFormatInfo Fr = NumberFormatInfo.ReadOnly(new NumberFormatInfo { NumberDecimalSeparator = ",", NegativeSign = "-" });

        // Le dernier changement vu d'une valeur : son sens, son avant, son après, et la date de la lecture qui l'a vu.
        sealed class Retenu { public bool Baisse; public double Avant, Apres; public DateDuMonde Date; }

        readonly RectTransform conteneur;
        readonly RawImage ecu;
        readonly Text nom, sousTitre;
        readonly Text[] valeurs = new Text[CELLULES.Count];
        readonly Infobulle[] bulles = new Infobulle[CELLULES.Count];
        readonly EmblemeCommande[] sens = new EmblemeCommande[CELLULES.Count];
        // La dernière lecture faite à un tick plus grand que la précédente, pour la maison montrée.
        string vueMaison; long vueTick; double[] vues; Retenu[] retenus = new Retenu[CLES.Length];
        // Les dernières lectures servies pour la maison montrée.
        string maison; Lecture<ComptesDeMaison> comptes; Lecture<PaysLu> pays; Lecture<OrdresDeGuerre> ordres;

        public string NomEcrit => nom.text;
        public string SousTitreEcrit => sousTitre.text;

        // `ecu` : l'icône du pays, dont le bouton ouvre son feuillet.
        public BarreDuPays(RectTransform bandeau, RawImage ecu)
        {
            this.ecu = ecu;
            nom = SocleInterface.Texte(bandeau, LECTURE, X_DU_NOM, 10, LARGEUR_DU_NOM, SocleInterface.Titre); nom.name = NOM_DU_PAYS;
            nom.rectTransform.sizeDelta = new Vector2(LARGEUR_DU_NOM, 36); nom.alignment = TextAnchor.MiddleLeft; nom.color = SocleInterface.Couleur("papier");
            // Un nom long rapetisse plutôt que de déborder sur les cellules.
            nom.resizeTextForBestFit = true; nom.resizeTextMinSize = 14; nom.resizeTextMaxSize = SocleInterface.Titre;
            sousTitre = SocleInterface.Texte(bandeau, "", X_DU_NOM, 46, LARGEUR_DU_NOM, 15); sousTitre.name = SOUS_TITRE;
            sousTitre.rectTransform.sizeDelta = new Vector2(LARGEUR_DU_NOM, 22); sousTitre.alignment = TextAnchor.MiddleLeft; sousTitre.color = SocleInterface.Couleur("or");
            sousTitre.resizeTextForBestFit = true; sousTitre.resizeTextMinSize = 11; sousTitre.resizeTextMaxSize = 15;
            conteneur = SocleInterface.Cadre(bandeau, NOM, X_DES_CELLULES, 0, FIN - X_DES_CELLULES, HAUTEUR);
            float x = 0;
            for (int i = 0; i < CELLULES.Count; i++)
            {
                if (i == JAUGES || i == JAUGES + 3)
                {
                    SocleInterface.Aplat(SocleInterface.Cadre(conteneur, "Filet", x + (ENTRE_GROUPES - 1) / 2 - 6, 18, 1, HAUTEUR - 36), SocleInterface.Couleur("metal"));
                    x += ENTRE_GROUPES;
                }
                var cellule = SocleInterface.Cadre(conteneur, CELLULES[i], x, 0, LARGEURS[i], HAUTEUR);
                var fond = cellule.gameObject.AddComponent<Image>(); fond.color = Color.clear; // l'infobulle se lit au survol de toute la cellule
                SocleInterface.Icone(cellule, "BarreDuPays/" + ICONES[i], 0, (HAUTEUR - COTE) / 2, COTE);
                var valeur = SocleInterface.Texte(cellule, "", COTE + ECART, 0, LARGEURS[i] - COTE - ECART, 20); valeur.name = VALEUR;
                valeur.rectTransform.sizeDelta = new Vector2(LARGEURS[i] - COTE - ECART, HAUTEUR); valeur.alignment = TextAnchor.MiddleLeft; valeur.horizontalOverflow = HorizontalWrapMode.Overflow;
                valeur.color = SocleInterface.Couleur("papier"); valeurs[i] = valeur;
                bulles[i] = cellule.gameObject.AddComponent<Infobulle>();
                if (i >= JAUGES) sens[i] = EmblemeCommande.Signe(cellule, "hausse", COTE + ECART, HAUTEUR - 20, 10, SocleInterface.Couleur("vert-de-gris"));
                x += LARGEURS[i];
            }
            foreach (var texte in bandeau.GetComponentsInChildren<Text>(true)) texte.supportRichText = false;
            Montrer(false);
        }

        void Montrer(bool cellules) { if (conteneur.gameObject.activeSelf != cellules) conteneur.gameObject.SetActive(cellules); }

        // `choisi` : le pays que le joueur vient de prendre, nommé tant que le monde n'a pas servi sa maison ; `duJoueur` : le pays de sa
        // maison ; `couleur` : celle que la carte donne à ce pays, nulle tant qu'elle ne l'a pas peint.
        public void Afficher(LecturePartie partie, string choisi, string duJoueur, Color? couleur)
        {
            var monde = partie.Monde;
            ecu.color = couleur ?? SocleInterface.Couleur("papier");
            if (monde == null) { Titrer(LECTURE, ""); if (maison == null) Montrer(false); return; }
            if (!monde.Presente) { string pris = duJoueur ?? choisi; Titrer(pris ?? PANNE, pris == null ? "" : PANNE); Montrer(false); return; }
            string id = monde.Donnees.MaisonDuJoueur;
            if (id == null)
            {
                maison = null; Montrer(false);
                if (partie.Recu?.Acceptee == true) Titrer(choisi ?? CHOIX_RECU, choisi == null ? "" : CHOIX_RECU); else Titrer(SANS_PAYS, "");
                return;
            }
            if (id != maison) { maison = id; comptes = null; pays = null; ordres = null; }
            // Une lecture d'une autre maison ne se montre pas ; une absence remplace la valeur d'avant, une lecture en cours non.
            if (partie.Comptes != null && (!partie.Comptes.Presente || partie.Comptes.Donnees.Maison.Id == id)) comptes = partie.Comptes;
            if (partie.Pays != null && (!partie.Pays.Presente || partie.Pays.Donnees.MaisonId == id)) pays = partie.Pays;
            if (partie.Ordres != null && (!partie.Ordres.Presente || partie.Ordres.Donnees.MaisonId == id)) ordres = partie.Ordres;
            if (pays != null && pays.Presente) Noter(pays.Donnees);
            string maisonNommee = comptes != null && comptes.Presente ? comptes.Donnees.Maison.Nom : null;
            Titrer(duJoueur ?? maisonNommee ?? CHOIX_RECU, maisonNommee == null ? "" : "Maison " + DossierTerritoire.De(maisonNommee));
            Montrer(true);
            Grain(id); Hommes(id);
            for (int i = 0; i < CLES.Length; i++) Reserve(i, id);
        }

        void Titrer(string pays, string sous)
        {
            if (nom.text != pays) nom.text = pays;
            if (sousTitre.text != (sous ?? "")) sousTitre.text = sous ?? "";
        }

        void Ecrire(int cellule, string valeur, string phrase, int variation = 0)
        {
            if (valeurs[cellule].text != valeur) valeurs[cellule].text = valeur;
            bulles[cellule].phrase = phrase;
            if (sens[cellule] == null) return;
            sens[cellule].gameObject.SetActive(variation != 0);
            if (variation != 0) sens[cellule].Changer(variation > 0 ? "hausse" : "baisse", SocleInterface.Couleur(variation > 0 ? "vert-de-gris" : "cuivre"));
        }

        void Absente(int cellule, string titre, string cause) => Ecrire(cellule, ABSENTE, titre + "\n" + (cause == null ? EN_LECTURE : char.ToUpperInvariant(cause[0]) + cause.Substring(1) + (cause.EndsWith(".") ? "" : ".")));

        // Le grain du grenier de la maison, et, au survol, ce que trente jours y ont fait entrer et sortir.
        void Grain(string id)
        {
            const string titre = "Votre grenier";
            if (comptes == null || !comptes.Presente) { Absente(0, titre, comptes == null ? null : TexteDuMonde.Absence(comptes.Absence, id)); return; }
            var lus = comptes.Donnees; double kg = 0;
            if (lus.Grenier == null || !lus.Grenier.TryGetValue("nourriture", out kg) && lus.Grenier.Count > 0) { Absente(0, titre, "le monde ne sert pas de grenier à votre maison"); return; }
            var l = new List<string> { titre + " : " + TexteDuMonde.Masse(kg) + " de grain", "", "En trente jours :", "  prélevé sur vos lieux : " + TexteDuMonde.Masse(lus.Flux.PreleveKg), "  reçu au grenier : " + TexteDuMonde.Masse(lus.Flux.RecuKg) };
            if (lus.Flux.DuEnvoyeKg > 0) l.Add("  dû à votre suzerain : " + TexteDuMonde.Masse(lus.Flux.DuEnvoyeKg));
            l.Add(""); l.Add(DossierMaison.Prelevement(lus.Part) + " de la récolte");
            Ecrire(0, TexteDuMonde.Masse(kg), string.Join("\n", l));
        }

        // Les hommes que la capitale peut encore donner, et ceux qui sont déjà sous les armes.
        void Hommes(string id)
        {
            const string titre = "Hommes à lever";
            if (ordres == null || !ordres.Presente) { Absente(1, titre, ordres == null ? null : TexteDuMonde.Absence(ordres.Absence, id)); return; }
            var lus = ordres.Donnees; long libres = lus.Levee.Lieux.Sum(x => x.HommesMax), armes = lus.Armees.Sum(a => a.Hommes);
            var l = new List<string> { titre + " : " + Compte(libres), "Sous les armes : " + Compte(armes) };
            if (lus.Levee.Refus != null) { l.Add(""); l.Add(GestesDesJauges.Raison(lus.Levee.Refus, id)); }
            Ecrire(1, TexteDuMonde.Nombre(libres), string.Join("\n", l));
        }
        static string Compte(long hommes) => TexteDuMonde.Nombre(hommes) + (hommes > 1 ? " hommes" : " homme");

        // Une jauge ou une réserve, lue sur `/pays`.
        void Reserve(int i, string id)
        {
            int cellule = JAUGES + i; string titre = CELLULES[cellule];
            if (pays == null || !pays.Presente) { Absente(cellule, titre, pays == null ? null : TexteDuMonde.Absence(pays.Absence, id)); return; }
            var lu = pays.Donnees; bool jauge = i < 3;
            if (!(jauge ? lu.Jauges.ContainsKey(CLES[i]) : lu.Points.ContainsKey(CLES[i]))) { Absente(cellule, titre, "le monde ne la sert pas"); return; }
            double valeur = jauge ? lu.Jauges[CLES[i]].Valeur : lu.Points[CLES[i]].Valeur;
            Ecrire(cellule, Entier(valeur), jauge ? Jauge(lu, i) : Points(lu, i, id), retenus[i] == null ? 0 : retenus[i].Baisse ? -1 : 1);
        }

        // Un nombre entier, arrondi vers le bas : 5,9 points n'en paient pas six.
        static string Entier(double v) => Math.Floor(v + 1e-9).ToString("0", Fr);

        // Compare une lecture à celle d'avant : un changement est retenu avec son sens ; une autre maison ou un tick plus petit efface tout.
        void Noter(PaysLu lu)
        {
            if (!CLES.Select((c, i) => i < 3 ? lu.Jauges.ContainsKey(c) : lu.Points.ContainsKey(c)).All(servie => servie)) return;
            if (vues != null && lu.MaisonId == vueMaison && lu.Tick == vueTick) return;
            var lues = CLES.Select((c, i) => i < 3 ? lu.Jauges[c].Valeur : lu.Points[c].Valeur).ToArray();
            if (vues == null || lu.MaisonId != vueMaison || lu.Tick < vueTick) retenus = new Retenu[CLES.Length];
            else for (int i = 0; i < CLES.Length; i++)
                if (lues[i] != vues[i]) retenus[i] = new Retenu { Baisse = lues[i] < vues[i], Avant = vues[i], Apres = lues[i], Date = lu.Date };
            vueMaison = lu.MaisonId; vueTick = lu.Tick; vues = lues;
        }

        string Fin(PaysLu lu, int i)
        {
            var r = retenus[i];
            return r == null ? "" : "\n" + (r.Baisse ? "En baisse" : "En hausse") + " depuis le " + TexteDuMonde.Date(r.Date) + " : de " + TexteDuMonde.Points(r.Avant) + " à " + TexteDuMonde.Points(r.Apres) + ".";
        }

        string Jauge(PaysLu lu, int i)
        {
            var j = lu.Jauges[CLES[i]];
            string phrase = j.Nom + " : " + TexteDuMonde.Points(j.Valeur) + ", de " + TexteDuMonde.Points(j.Minimum) + " à " + TexteDuMonde.Points(j.Maximum) + "\n" + char.ToUpperInvariant(j.Dit[0]) + j.Dit.Substring(1) + ".";
            var poses = lu.Poses.Where(p => p.Jauge == CLES[i]).Select(p => p.NomDeLaGrandeur + " : " + TexteDuMonde.Pourcentage(p.Valeur)).ToArray();
            return phrase + (poses.Length > 0 ? "\n" + string.Join("\n", poses) : "") + Fin(lu, i);
        }

        string Points(PaysLu lu, int i, string id)
        {
            var p = lu.Points[CLES[i]];
            string phrase = p.Nom + " : " + TexteDuMonde.Points(p.Valeur) + ", au plus " + TexteDuMonde.Points(p.Plafond) + "\n" + char.ToUpperInvariant(p.Dit[0]) + p.Dit.Substring(1) + ".\n";
            phrase += lu.Competences == null || p.ParMois == null
                ? "Le chef de votre maison n'est pas connu : aucun point ne vient de lui (" + TexteDuMonde.Absence(lu.SansChef ?? "chef non connu", id) + ")."
                : "+" + TexteDuMonde.Points(p.ParMois.Value) + " par mois : " + p.Domaine + " du chef, " + TexteDuMonde.Points(lu.Competences[p.Domaine]) + ".";
            return phrase + Fin(lu, i);
        }
    }
}
