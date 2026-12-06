

function BulletInput({ bullets, setBullets }) {
  
  return (
    <div style={{ padding: "20px" }}>
      <h1>Bullet Points</h1>

      <textarea
        placeholder="Enter your bullet points here..."
        value={bullets}
        onChange={(e) => setBullets(e.target.value)}
        rows={8}
        cols={40}
      />

      <h3>You typed:</h3>

      <p style={{ whiteSpace: "pre-wrap" }}>
        {bullets}
      </p>
    </div>
  );
}

export default BulletInput;