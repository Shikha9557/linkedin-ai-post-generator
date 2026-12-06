function OutputCard({ generatedPost, errorMessage = "", isLoading = false }) {
  return (
    <div>
      <h2>Generated LinkedIn Post</h2>

      {isLoading && <p role="status">Generating your LinkedIn post...</p>}

      {errorMessage && (
        <div role="alert" style={{ color: "#b91c1c", marginBottom: "8px" }}>
          {errorMessage}
        </div>
      )}

      <div style={{ whiteSpace: "pre-wrap" }}>
        {generatedPost
          ? generatedPost
          : "Your generated post will appear here..."}
      </div>
    </div>
  );
}

export default OutputCard;
