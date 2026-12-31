using System;
using System.Linq;
using System.Reflection;
using NUnit.Framework;
using UnityEngine;

namespace Forge.Pont.Tests
{
    public sealed class PortDuServiceTests
    {
        [TestCase("Forge.exe -forgeCarte", 8000)]
        [TestCase("Forge.exe -forgePort 8123 -forgeCarte", 8123)]
        [TestCase("Forge.exe -forgePort 65535", 65535)]
        public void LaLigneDeCommandeNommeLePort(string ligne, int attendu) => Assert.AreEqual(attendu, PortDuService.Lire(ligne.Split(' ')), ligne);

        [TestCase("Forge.exe -forgePort")]
        [TestCase("Forge.exe -forgePort abc")]
        [TestCase("Forge.exe -forgePort 0")]
        [TestCase("Forge.exe -forgePort 65536")]
        [TestCase("Forge.exe -forgePort -8000")]
        public void MalEcritIlSeRefuse(string ligne) => Assert.Throws<ArgumentException>(() => PortDuService.Lire(ligne.Split(' ')), ligne);

        // Un port gardé par une scène passerait devant celui de la ligne de commande : la vue lirait le monde d'un autre.
        [Test]
        public void AucuneVueNeGardeSonPortDansSaScene()
        {
            var champs = AppDomain.CurrentDomain.GetAssemblies().Where(a => a.GetName().Name.StartsWith("Forge.", StringComparison.Ordinal) || a.GetName().Name == "Assembly-CSharp").SelectMany(a => a.GetTypes())
                .Where(t => typeof(MonoBehaviour).IsAssignableFrom(t)).SelectMany(t => t.GetFields(BindingFlags.Instance | BindingFlags.Public | BindingFlags.DeclaredOnly)).Where(f => f.Name == "port" && f.FieldType == typeof(int)).ToArray();
            Assert.GreaterOrEqual(champs.Length, 7, "les vues qui portent un port n'ont pas été trouvées"); CollectionAssert.IsEmpty(champs.Where(f => !f.IsNotSerialized).Select(f => f.DeclaringType.Name).ToArray(), "ces vues gardent leur port dans la scène");
        }
    }
}
