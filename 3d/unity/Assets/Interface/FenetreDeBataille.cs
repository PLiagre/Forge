using System;
using System.Linq;
using System.Threading.Tasks;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // La fenêtre d'une bataille. Avant le combat : les deux camps face à face, leurs forces, le lieu, la place s'il y en a une, et ce que le joueur peut en faire ; les jours du
    // monde attendent sa réponse. Après : qui l'emporte, et ce que la bataille a coûté à chacun. Fermée, elle se rouvre par l'alerte, par le bloc du temps ou par le signe de la
    // carte. Son camp est toujours à gauche.
    public sealed class FenetreDeBataille
    {
        public const string NOM = "Bataille", MENER = "Mener la bataille", REPRENDRE = "Reprendre la bataille", CONFIER = "Confier à mon capitaine", SE_DEROBER = "Se dérober", FERMER = "Fermer le bilan", ASSAUT = "Un assaut se confie à votre capitaine."; public const float LARGEUR = 760;
        const float MARGE = 14, PAGE = LARGEUR - 2 * MARGE, ENTRE = 8, HAUT_DU_GESTE = 44, ENTRE_GESTES = 12, GESTE = (PAGE - 2 * ENTRE_GESTES) / 3, ICONE = 26, DATE = 170; const double ATTENTE_S = 8;
        // Ce que fait un geste parti, tel que la fenêtre le dit à la place des boutons.
        const string PREND_PLACE = "Vos hommes prennent place…", LIVRE = "Votre capitaine livre bataille…", SE_RETIRE = "Vos hommes se retirent…";

        public readonly RectTransform Cadre; readonly RawImage icone, signe; readonly Text titre, date, dit; readonly PiecesDeBataille.BandeDesCamps bande; readonly PiecesDeBataille.BarreDesForces forces; readonly PiecesDeBataille.LignesEnMiroir lignes; readonly PiecesDeProvince.RangeeDeChiffres lieu, place; readonly BoutonIcone croix; readonly BoutonIcone[] boutons = new BoutonIcone[3]; readonly RectTransform attente;
        readonly EtatDuPays e; readonly MainDuJoueur m; readonly Func<ServiceDeBataille> service; readonly Func<long, LieuDeBataille> lireLeLieu; readonly Func<string, MaisonLue> lireLaMaison; readonly Action relire;
        long? voulue; double limite; string travail; bool cachee, sale; int version = -1; Geste principal; Action aFaire; Task<Lecture<BatailleLue>> livraison;

        public bool Ouverte => Cadre.gameObject.activeSelf;
        // La bataille montrée ; nulle, aucune ne l'est. Et celle qu'on tient, montrée ou non : demandée et pas encore lue, ou que le capitaine livre.
        public long? Montree => Ouverte ? voulue : null; public bool Occupee => voulue != null;

        // `service` : ce que la fenêtre demande au monde ; nul, on ne peut ni mener ni confier. `lieu` et `maison` : ce qu'on en a lu, ou nul. `relire` : le monde a changé, qu'on le relise.
        public FenetreDeBataille(Transform toile, EtatDuPays etat, MainDuJoueur main, Func<ServiceDeBataille> service, Func<long, LieuDeBataille> lieu, Func<string, MaisonLue> maison, Action relire)
        {
            e = etat; m = main; this.service = service; lireLeLieu = lieu; lireLaMaison = maison; this.relire = relire; Cadre = Pieces.Panneau(toile, NOM, Pieces.CENTRE, 0, 40, LARGEUR, 200); var tete = Pieces.Entete(Cadre, MotsDeLaGuerre.ENGAGER, "", Fermer, "Laisse la bataille en attente."); icone = tete.icone; titre = tete.titre; croix = tete.fermer;
            date = Pieces.Ecrire(titre.transform.parent, "Date", "", 0, 0, DATE, Pieces.ENTETE, Pieces.CORPS, Ton.Sourd, TextAnchor.MiddleRight); Pieces.Ancrer(date.rectTransform, Pieces.HAUT_DROITE, 44, 0);
            bande = new PiecesDeBataille.BandeDesCamps(Cadre, PAGE); forces = new PiecesDeBataille.BarreDesForces(Cadre, PAGE); lignes = new PiecesDeBataille.LignesEnMiroir(Cadre, PAGE); this.lieu = new PiecesDeProvince.RangeeDeChiffres(Cadre, PAGE); place = new PiecesDeProvince.RangeeDeChiffres(Cadre, PAGE);
            attente = SocleInterface.Cadre(Cadre, "En cours", 0, 0, PAGE, HAUT_DU_GESTE); signe = SocleInterface.Icone(attente, MotsDeLaGuerre.CAPITAINE, 0, (HAUT_DU_GESTE - ICONE) / 2, ICONE); dit = Pieces.Ecrire(attente, "Ce qui se fait", "", 0, 0, 0, HAUT_DU_GESTE, Pieces.VALEUR, Ton.Titre); Cadre.gameObject.SetActive(false);
        }

        // Montre cette bataille dès que l'état du pays la connaît. Pendant que le capitaine en livre une, aucune autre ne s'ouvre : elle n'attend que quelques secondes.
        public void Ouvrir(long bataille) { if (travail == LIVRE && bataille != voulue) return; if (bataille != voulue) { travail = null; Cadre.gameObject.SetActive(false); } voulue = bataille; cachee = false; limite = 0; sale = true; }
        // Une bataille que le capitaine livre se rouvre sur son issue.
        public void Fermer() { principal = null; Cadre.gameObject.SetActive(false); if (travail == LIVRE) { cachee = true; return; } voulue = null; travail = null; }
        // La touche Entrée : reprendre une bataille engagée, fermer un bilan. Devant une rencontre elle ne fait rien, pour qu'aucune touche n'engage des hommes par mégarde.
        public bool Valider() { var g = principal; if (!Ouverte || g == null || g.Refus != null) return false; g.Agir(); return true; }

        // --- À chaque image ------------------------------------------------------------------------------------------------------------------------

        public void Afficher(double maintenant)
        {
            if (aFaire != null && m.Depot?.EnVol != true) { var f = aFaire; aFaire = null; f(); } Ramasser(); if (voulue == null) return; var b = e.Bataille(voulue.Value);
            // Une bataille que le monde ne connaît pas encore s'attend quelques secondes, à compter du moment où il a répondu.
            if (b == null) { if (e.Affaires == null) return; if (limite == 0) limite = maintenant + ATTENTE_S; else if (maintenant > limite) { travail = null; Fermer(); } return; }
            limite = 0; if (b.Etat == EngagementLu.DEROBEE) { travail = null; Fermer(); return; } if (b.Etat == EngagementLu.FINIE && travail != null) { travail = null; cachee = false; sale = true; } if (cachee) return;
            if (!Ouverte) { Cadre.SetAsLastSibling(); Cadre.gameObject.SetActive(true); sale = true; } if (sale || version != e.Version) Ecrire(b);
        }

        // Le capitaine a fini : le monde se relit, et la fenêtre en montre le bilan. Il n'a pas pu finir : les gestes reviennent.
        void Ramasser()
        {
            if (livraison == null || !livraison.IsCompleted) return; var fini = livraison; livraison = null; relire?.Invoke(); bool rendue = !fini.IsFaulted && fini.Result.Presente;
            if (!rendue) m.Depot?.Dire("La bataille : le monde n'a pas répondu.", Ton.Mauvais); if (!rendue || fini.Result.Donnees.Etat != BatailleLue.FINIE) Rendre();
        }

        // --- Les gestes ----------------------------------------------------------------------------------------------------------------------------

        void Faire(string quoi) { travail = quoi; sale = true; }
        void Rendre() { travail = null; cachee = false; sale = true; }
        // Un ordre part dès que le précédent a son reçu. Accepté, il se tait : la fenêtre montre la suite. Refusé, il se dit et les gestes reviennent.
        void Ordonner(string json, string nom, Action suite) => aFaire = () => { if (m.Depot == null || !m.Depot.Envoyer(json, nom, suite, true, Rendre)) Rendre(); };

        void Mener(EngagementLu b, CampEngage mien)
        {
            long id = b.Identifiant; Faire(PREND_PLACE); Action entrer = () => { if (service()?.Entrer(id) == true) return; m.Depot?.Dire("Le champ de bataille ne s'ouvre pas.", Ton.Mauvais); Rendre(); };
            if (b.Etat == EngagementLu.RENCONTRE) Ordonner(IntentionsDeBataille.Livrer(e.Maison, id), MENER, entrer); else if (mien.Commande == CampDeBataille.CAPITAINE) Ordonner(IntentionsDeBataille.Confier(e.Maison, id, false), REPRENDRE, entrer); else entrer();
        }
        void Confier(EngagementLu b, CampEngage mien)
        {
            long id = b.Identifiant; Faire(LIVRE); Action livrer = () => { var s = service(); if (s == null) Rendre(); else livraison = Task.Run(() => s.Achever(id)); };
            Action confier = mien.Commande == CampDeBataille.CAPITAINE ? livrer : () => Ordonner(IntentionsDeBataille.Confier(e.Maison, id), CONFIER, livrer); if (b.Etat == EngagementLu.RENCONTRE) Ordonner(IntentionsDeBataille.Livrer(e.Maison, id), CONFIER, confier); else confier();
        }
        void SeDerober(EngagementLu b) { Faire(SE_RETIRE); Ordonner(IntentionsDeBataille.SeDerober(e.Maison, b.Identifiant), SE_DEROBER, relire); }

        Geste[] Gestes(EngagementLu b, CampEngage mien)
        {
            if (b.Etat == EngagementLu.FINIE) return new[] { new Geste(FERMER, "AlertesEtOrdres/coche", Fermer, new Bulle(FERMER, null, "Entrée")).Avec("Fermer") }; if (!b.Retient || mien == null) return new Geste[0];
            // Un assaut se livre par le capitaine : le champ de bataille ne montre pas encore une place à prendre.
            string sourd = service() == null ? CabinetDeCarte.SANS_MONDE : null, murs = sourd ?? (b.Assaut != null ? ASSAUT : null); var confier = new Geste(CONFIER, MotsDeLaGuerre.CAPITAINE, () => Confier(b, mien), "Il la livre jusqu'au bout.").Avec(CONFIER).Si(sourd);
            if (b.Etat == EngagementLu.EN_COURS) return new[] { new Geste(REPRENDRE, MotsDeLaGuerre.ENGAGER, () => Mener(b, mien), "Vous commandez sur le champ, là où elle en est.", "Entrée").Avec(REPRENDRE).Si(murs).Grave(), confier };
            bool assaut = b.Assaut != null && mien.Assaillant; return new[] { new Geste(MENER, MotsDeLaGuerre.ENGAGER, () => Mener(b, mien), "Vous commandez sur le champ.").Avec(MENER).Si(murs).Grave(), confier,
                new Geste(SE_DEROBER, "Bataille/replier", () => SeDerober(b), assaut ? "Vos hommes renoncent à l'assaut ; le siège continue." : "Vos hommes marchent vers un refuge et laissent une part de leurs vivres.").Avec(SE_DEROBER).Si(MotsDuPays.Raison(b.RefusDeSeDerober, e.Maison)) };
        }

        // --- Ce qu'elle montre ---------------------------------------------------------------------------------------------------------------------

        static Color Couleur(string pays) => CabinetDeCarte.Couleurs?.Couleur(pays) ?? CouleursDesPays.Repli(pays);

        void Ecrire(EngagementLu b)
        {
            version = e.Version; sale = false; bool finie = b.Etat == EngagementLu.FINIE; var mien = e.MonCamp(b); CampEngage gauche = mien ?? b.Camps[0], droite = b.Contre(gauche);
            // Avant le combat, le bloc du temps dit le jour ; le bilan garde celui où l'on s'est battu.
            icone.texture = SocleInterface.Planche(MotsDeLaGuerre.Signe(MotsDeLaGuerre.Issue(e, b))); date.text = finie ? TexteDuMonde.Date(b.Date) : ""; croix.Geste.Bulle = new Bulle("Fermer", finie || travail != null ? null : "Laisse la bataille en attente.", "Échap"); croix.Regler(croix.Geste); Pieces.Couper(titre, MotsDeLaGuerre.Titre(e, b), LARGEUR - DATE - 100);
            string deGauche = e.NomDe(gauche.Maison), deDroite = e.NomDe(droite.Maison); CampMontre a = Montrer(b, gauche), z = Montrer(b, droite); Bulle Des(string nom, string phrase, Func<CampEngage, string> valeur) => new Bulle(nom, phrase).Ligne(deGauche, valeur(gauche)).Ligne(deDroite, valeur(droite));
            var engages = Des(finie ? "Hommes engagés" : "Hommes", null, c => TexteDuMonde.Nombre(c.Hommes)); if (finie) { var (signeDeLaFin, mot, phrase) = MotsDeLaGuerre.Fin(b.Issue.Regle); bande.Ecrire(a, z, signeDeLaFin, mot, new Bulle(mot, phrase)); } else bande.Ecrire(a, z, MotsDeLaGuerre.MELEE, null, engages);
            var (teinteA, teinteZ) = PiecesDeBataille.Teintes(a.Livree, z.Livree); forces.Ecrire(gauche.Hommes, droite.Hommes, teinteA, teinteZ, engages); float y = Pieces.ENTETE + 1 + ENTRE; Poser(bande.Cadre, ref y, PiecesDeBataille.BandeDesCamps.HAUTEUR); Poser(forces.Cadre, ref y, PiecesDeBataille.BarreDesForces.HAUTEUR, 4);

            LigneDeCamps Arme(string signe, string nom, Func<CampEngage, long> n) => new LigneDeCamps { Icone = "Bataille/" + signe, Mot = nom, Gauche = n(gauche), Droite = n(droite), TeinteGauche = teinteA, TeinteDroite = teinteZ, Bulle = Des(nom, null, c => TexteDuMonde.Nombre(n(c))) };
            LigneDeCamps Perte(string signe, string nom, string phrase, Ton ton, Func<BilanDeCamp, long> n) => new LigneDeCamps { Icone = signe, Mot = nom, Gauche = n(gauche.Bilan), Droite = n(droite.Bilan), TeinteGauche = Pieces.Couleur(ton), TeinteDroite = Pieces.Couleur(ton), Bulle = Des(nom, phrase, c => TexteDuMonde.Nombre(n(c.Bilan)) + " sur " + TexteDuMonde.Nombre(c.Hommes)) };
            float haut = finie ? lignes.Ecrire(Perte("Grandeurs/tombe", "Morts", null, Ton.Mauvais, x => x.Morts), Perte("Bataille/blesse", "Blessés", "Ils rentrent chez eux.", Ton.Attention, x => x.Blesses), Perte("Bataille/fuyard", "Fuyards", "Ils ont quitté le champ et rentrent chez eux.", Ton.Sourd, x => x.Fuyards), Perte("BarreDuPays/hommes", "Restent", "Encore sous les armes.", Ton.Bon, x => x.Restent))
                : lignes.Ecrire(Arme("pietons", "Piétons", c => c.Pietons), Arme("tireurs", "Tireurs", c => c.Tireurs), Arme("cavaliers", "Cavaliers", c => c.Cavaliers)); Poser(lignes.Cadre, ref y, haut);

            lieu.Cadre.gameObject.SetActive(!finie); if (!finie) { lieu.Ecrire(MotsDeLaGuerre.DuLieu(lireLeLieu(b.Identifiant))); Poser(lieu.Cadre, ref y, PiecesDeProvince.RangeeDeChiffres.HAUTEUR, b.Assaut != null ? 4 : ENTRE); }
            // Devant une place : ses murs et ce qu'on a bâti contre eux ; après l'assaut, ce qu'il lui a coûté. En rase campagne, les vivres que le vainqueur a pris.
            var dites = !finie ? b.Assaut == null ? null : MotsDeLaGuerre.DeLaPlace(b.Assaut, mien != null && !mien.Assaillant) : b.Assaut != null ? MotsDeLaGuerre.DuSac(b, mien) : b.VivresKg > 0 ? new[] { MotsDeLaGuerre.VivresPris(b.VivresKg) } : null; place.Cadre.gameObject.SetActive(dites != null); if (dites != null) { place.Ecrire(dites); Poser(place.Cadre, ref y, PiecesDeProvince.RangeeDeChiffres.HAUTEUR); }

            var gestes = Gestes(b, mien); principal = travail != null || b.Etat == EngagementLu.RENCONTRE ? null : gestes.FirstOrDefault(); y += 4; attente.gameObject.SetActive(travail != null); float x0 = MARGE + (PAGE - gestes.Length * GESTE - (gestes.Length - 1) * ENTRE_GESTES) / 2;
            for (int i = 0; i < boutons.Length; i++) { bool sert = travail == null && i < gestes.Length; if (sert) (boutons[i] ??= new BoutonIcone(Cadre, GESTE, HAUT_DU_GESTE, ICONE)).Placer(x0 + i * (GESTE + ENTRE_GESTES), y).Regler(gestes[i]); boutons[i]?.Montrer(sert); }
            if (travail != null) { signe.texture = SocleInterface.Planche(travail == LIVRE ? MotsDeLaGuerre.CAPITAINE : travail == SE_RETIRE ? "Bataille/replier" : MotsDeLaGuerre.ENGAGER); dit.text = travail; float ecrit = Mathf.Ceil(dit.preferredWidth), debut = (PAGE - ICONE - 10 - ecrit) / 2; signe.rectTransform.anchoredPosition = new Vector2(debut, signe.rectTransform.anchoredPosition.y); dit.rectTransform.anchoredPosition = new Vector2(debut + ICONE + 10, 0); dit.rectTransform.sizeDelta = new Vector2(ecrit, HAUT_DU_GESTE); attente.anchoredPosition = new Vector2(MARGE, -y); }
            // Une hauteur paire : la fenêtre se centre sans tomber entre deux points.
            Cadre.sizeDelta = new Vector2(LARGEUR, 2 * Mathf.Ceil((y + (travail != null || gestes.Length > 0 ? HAUT_DU_GESTE + MARGE : ENTRE)) / 2));
        }
        static void Poser(RectTransform cadre, ref float y, float hauteur, float apres = ENTRE) { cadre.anchoredPosition = new Vector2(MARGE, -y); y += hauteur + apres; }

        CampMontre Montrer(EngagementLu b, CampEngage c)
        {
            string pays = CarteDeLaGuerre.PaysDeLaMaison(e.Carte, c.Maison), nom = e.NomDe(c.Maison), entier = c.Chef == null ? "Sans chef" : lireLaMaison(c.Maison)?.Chef; var couleur = Couleur(pays); bool finie = b.Issue != null, gagne = finie && b.Issue.Vainqueur == c.Numero; string role = c.Assaillant ? "Assaillant" : "Défenseur";
            var dite = new Bulle(nom, entier).Ligne(role).Ligne("Hommes", TexteDuMonde.Nombre(c.Hommes)); if (c.Chef != null) dite.Ligne("Compétence de guerre", MotsDuPays.Entier(c.Guerre)); if (!finie) dite.Ligne("Commande", c.Commande == CampDeBataille.JOUEUR ? "vous" : "un capitaine");
            // Le nom du chef s'écrit sans son titre, que l'infobulle garde.
            return new CampMontre { Nom = nom, Chef = entier?.Split(',')[0] ?? "", Ecu = Blasons.De(e.Armes, pays, couleur), Livree = Blasons.Livree(e.Armes, pays, couleur), Signe = finie ? gagne ? "Bataille/victoire" : "Bataille/defaite" : c.Assaillant ? "AlertesEtOrdres/attaque" : b.Assaut != null ? MotsDeLaGuerre.GARNISON : "Cabinet/ecu", Dit = finie ? gagne ? "Vainqueur" : "Vaincu" : role, Ton = finie ? gagne ? Ton.Section : Ton.Sourd : Ton.Normal, Eteint = finie && !gagne, Bulle = dite };
        }
    }
}
