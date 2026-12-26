// LiveStudy 2026-12-26. Drop the GitVersion build-time dependency on upstream history.
// Keep the upstream version API shape. Unknown Git fields intentionally remain empty.
internal static class GitVersionInformation
{
    public const string Major = "2", Minor = "20", Patch = "0";
    public const string MajorMinorPatch = Major + "." + Minor + "." + Patch;
    public const string PreReleaseLabel = "livestudy", PreReleaseNumber = "1";
    public const string PreReleaseTag = PreReleaseLabel + "." + PreReleaseNumber;
    public const string PreReleaseTagWithDash = "-" + PreReleaseTag;
    public const string PreReleaseLabelWithDash = "-" + PreReleaseLabel;
    public const string SemVer = MajorMinorPatch + PreReleaseTagWithDash;
    public const string FullSemVer = SemVer, InformationalVersion = SemVer;
    public const string AssemblySemVer = MajorMinorPatch + ".0", AssemblySemFileVer = AssemblySemVer;
    public const string NuGetVersion = SemVer, NuGetVersionV2 = SemVer;
    public const string NuGetPreReleaseTag = PreReleaseTag, NuGetPreReleaseTagV2 = PreReleaseTag;
    public const string LegacySemVer = SemVer, LegacySemVerPadded = SemVer;
    public const string VersionSourceSha = "a27640a33bcc35e09c76111c14e1d3627805e483";
    public const string WeightedPreReleaseNumber = "", BuildMetaData = "", BuildMetaDataPadded = "";
    public const string FullBuildMetaData = "", BranchName = "", EscapedBranchName = "";
    public const string Sha = "", ShortSha = "", CommitsSinceVersionSource = "";
    public const string CommitsSinceVersionSourcePadded = "", UncommittedChanges = "", CommitDate = "";
}
