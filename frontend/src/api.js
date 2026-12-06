import axios from "axios";

export const MAX_BULLETS_LENGTH = 4000;

const API_BASE_URL =
  import.meta.env?.VITE_API_BASE_URL || "http://127.0.0.1:8000";

const API = axios.create({
  baseURL: API_BASE_URL,
  timeout: 45000,
});

export const generatePost = (data) => {
  return API.post("/generate", data);
};

export function extractErrorMessage(error) {
  if (error?.code === "ECONNABORTED") {
    return "Request timed out. Please try again.";
  }

  const detail = error?.response?.data?.detail;
  if (typeof detail === "string" && detail.trim()) {
    return detail;
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const firstMsg = detail.find((item) => typeof item?.msg === "string")?.msg;
    if (firstMsg) {
      return firstMsg;
    }
  }

  if (error && !error.response && error.isAxiosError) {
    return "Unable to reach the backend server. Please make sure it is running.";
  }

  if (typeof error?.message === "string" && error.message.trim() && !error.response) {
    return error.message;
  }

  return "Something went wrong. Please try again.";
}

export async function submitPostGeneration({
  bullets,
  tone,
  length,
  emojiLevel,
  isLoading,
  postGenerator = generatePost,
  setIsLoading,
  setErrorMessage,
  setGeneratedPost,
}) {
  if (isLoading) {
    return false;
  }

  const trimmedBullets = typeof bullets === "string" ? bullets.trim() : "";
  if (!trimmedBullets) {
    setErrorMessage("Please enter at least one bullet point before generating.");
    return false;
  }

  if (trimmedBullets.length > MAX_BULLETS_LENGTH) {
    setErrorMessage(
      `Bullet points must be ${MAX_BULLETS_LENGTH} characters or fewer.`
    );
    return false;
  }

  setErrorMessage("");
  setIsLoading(true);

  try {
    const response = await postGenerator({
      bullets: trimmedBullets,
      tone,
      length,
      emojiLevel,
    });

    const post = response?.data?.post;
    if (typeof post !== "string" || !post.trim()) {
      throw new Error("Received an empty or invalid response from the server.");
    }

    setGeneratedPost(post);
    return true;
  } catch (error) {
    console.error(error);
    setErrorMessage(extractErrorMessage(error));
    return false;
  } finally {
    setIsLoading(false);
  }
}
