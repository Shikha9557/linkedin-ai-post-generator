function GenerateButton({ onGenerate, isLoading = false, disabled = false }) {
  return (
    <button
      type="button"
      onClick={onGenerate}
      disabled={isLoading || disabled}
    >
      {isLoading ? "Generating..." : "Generate Post"}
    </button>
  );
}

export default GenerateButton;
