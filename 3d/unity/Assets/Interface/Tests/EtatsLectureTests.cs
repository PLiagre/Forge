using System;
using System.Linq;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface.Tests
{
    public sealed class EtatsLectureTests
    {
        GameObject racine;
        Text texte;

        [SetUp] public void Ouvrir()
        {
            racine = new GameObject("Lecture de contrôle");
            texte = SocleInterface.Texte(racine.transform, "Ancienne mesure : 37 kg", 0, 0, 600);
        }

        [TearDown] public void Fermer() => UnityEngine.Object.DestroyImmediate(racine);

        [TestCase(EtatLecture.Attente, "… En attente")]
        [TestCase(EtatLecture.Absence, "— Donnée absente")]
        [TestCase(EtatLecture.Refus, "× Demande refusée")]
        [TestCase(EtatLecture.Panne, "! Le monde ne répond pas")]
        public void ChaqueEtatRemplaceLaMesureAvecSonMotif(EtatLecture etat, string titre)
        {
            EtatsLecture.Afficher(texte, etat, "Motif fourni par la source.");
            Assert.That(texte.text, Is.EqualTo(titre + "\nMotif fourni par la source."));
            Assert.That(texte.text, Does.Not.Contain("37"));
        }

        [TestCase(null)]
        [TestCase("")]
        [TestCase("   ")]
        public void UneCauseManquanteEstRefuseeAvantAffichage(string absent)
        {
            Assert.Throws<ArgumentException>(() => EtatsLecture.Afficher(texte, EtatLecture.Refus, absent));
            Assert.That(texte.text, Is.EqualTo("Ancienne mesure : 37 kg"));
        }

        [Test] public void UnEtatInconnuEstRefuseAvantAffichage()
        {
            Assert.Throws<ArgumentOutOfRangeException>(() => EtatsLecture.Afficher(texte, (EtatLecture)99, "Cause"));
            Assert.That(texte.text, Is.EqualTo("Ancienne mesure : 37 kg"));
        }

        [Test] public void UneCauseLongueResteLisibleEtNePeutPasMasquerDuTexte()
        {
            string cause = string.Join(" ", Enumerable.Repeat("<size=0>Motif fourni</size>", 12));
            EtatsLecture.Afficher(texte, EtatLecture.Panne, cause);
            Assert.That(texte.supportRichText, Is.False);
            Assert.That(texte.text, Does.EndWith(cause));
            Assert.That(texte.rectTransform.rect.height, Is.GreaterThanOrEqualTo(texte.preferredHeight));
        }
    }
}
