import Header from "./components/Header";
import BulletInput from "./components/BulletInput";
import ToneSelector from "./components/ToneSelector";
import LengthSelector from "./components/LengthSelector";
import EmojiSelector from "./components/EmojiSelector";
import GenerateButton from "./components/GenerateButton";
import OutputCard from "./components/OutputCard";
import { generatePost, submitPostGeneration } from "./api";

import { useState } from "react";
import "./App.css";

function App({ postGenerator = generatePost } = {}) {
  const [bullets, setBullets] = useState("");
  const [tone, setTone] = useState("Professional");
  const [length, setLength] = useState("Medium");
  const [emojiLevel, setEmojiLevel] = useState("Medium");
  const [generatedPost, setGeneratedPost] = useState("");
  const [errorMessage, setErrorMessage] = useState("");
  const [isLoading, setIsLoading] = useState(false);

  async function handleGenerate() {
    await submitPostGeneration({
      bullets,
      tone,
      length,
      emojiLevel,
      isLoading,
      postGenerator,
      setIsLoading,
      setErrorMessage,
      setGeneratedPost,
    });
  }

  return (
    <>
      <Header />
      <BulletInput
        bullets={bullets}
        setBullets={setBullets}
      />
      <ToneSelector
        tone={tone}
        setTone={setTone}
      />
      <LengthSelector
        length={length}
        setLength={setLength}
      />
      <EmojiSelector
        emojiLevel={emojiLevel}
        setEmojiLevel={setEmojiLevel}
      />
      <GenerateButton
        onGenerate={handleGenerate}
        isLoading={isLoading}
      />
      <OutputCard
        generatedPost={generatedPost}
        errorMessage={errorMessage}
        isLoading={isLoading}
      />
    </>
  );
}

export default App;
