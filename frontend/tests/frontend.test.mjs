import assert from "node:assert/strict";
import { after, before, describe, it } from "node:test";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

let viteServer;
let apiMod;
let App;
let GenerateButton;
let OutputCard;

before(async () => {
  viteServer = await createServer({
    server: { middlewareMode: true },
    appType: "custom",
    logLevel: "silent",
  });
  apiMod = await viteServer.ssrLoadModule("/src/api.js");
  App = (await viteServer.ssrLoadModule("/src/App.jsx")).default;
  GenerateButton = (await viteServer.ssrLoadModule("/src/components/GenerateButton.jsx")).default;
  OutputCard = (await viteServer.ssrLoadModule("/src/components/OutputCard.jsx")).default;
});

after(async () => {
  if (viteServer) {
    await viteServer.close();
  }
});

describe("Frontend components and submission flow", () => {
  it("renders GenerateButton idle and loading states", () => {
    const idleHtml = renderToStaticMarkup(
      React.createElement(GenerateButton, { onGenerate: () => {}, isLoading: false })
    );
    assert.match(idleHtml, /Generate Post/);
    assert.doesNotMatch(idleHtml, /disabled/);

    const loadingHtml = renderToStaticMarkup(
      React.createElement(GenerateButton, { onGenerate: () => {}, isLoading: true })
    );
    assert.match(loadingHtml, /Generating\.\.\./);
    assert.match(loadingHtml, /disabled/);
  });

  it("renders OutputCard idle, loading, error, and post states", () => {
    const idleHtml = renderToStaticMarkup(
      React.createElement(OutputCard, { generatedPost: "", errorMessage: "", isLoading: false })
    );
    assert.match(idleHtml, /Your generated post will appear here\.\.\./);
    assert.doesNotMatch(idleHtml, /role="alert"/);
    assert.doesNotMatch(idleHtml, /role="status"/);

    const loadingHtml = renderToStaticMarkup(
      React.createElement(OutputCard, { generatedPost: "", errorMessage: "", isLoading: true })
    );
    assert.match(loadingHtml, /role="status"/);
    assert.match(loadingHtml, /Generating your LinkedIn post\.\.\./);

    const errorHtml = renderToStaticMarkup(
      React.createElement(OutputCard, {
        generatedPost: "Previous post",
        errorMessage: "AI service rate limit reached.",
        isLoading: false,
      })
    );
    assert.match(errorHtml, /role="alert"/);
    assert.match(errorHtml, /AI service rate limit reached\./);
    assert.match(errorHtml, /Previous post/);
  });

  it("renders initial App without crashing", () => {
    const html = renderToStaticMarkup(React.createElement(App));
    assert.match(html, /LinkedIn Post Writer/);
    assert.match(html, /Generate Post/);
    assert.match(html, /Your generated post will appear here\.\.\./);
  });

  it("rejects empty, whitespace, and oversized bullets without calling API", async () => {
    for (const invalidBullets of ["", "   \n\t ", "a".repeat(apiMod.MAX_BULLETS_LENGTH + 1)]) {
      let called = false;
      let loadingStates = [];
      let errorMessage = "";
      let generatedPost = "";

      const ok = await apiMod.submitPostGeneration({
        bullets: invalidBullets,
        tone: "Professional",
        length: "Medium",
        emojiLevel: "Medium",
        isLoading: false,
        postGenerator: async () => {
          called = true;
          return { data: { post: "Should not run" } };
        },
        setIsLoading: (val) => loadingStates.push(val),
        setErrorMessage: (msg) => {
          errorMessage = msg;
        },
        setGeneratedPost: (post) => {
          generatedPost = post;
        },
      });

      assert.equal(ok, false);
      assert.equal(called, false);
      assert.deepEqual(loadingStates, []);
      assert.ok(errorMessage.length > 0);
      assert.equal(generatedPost, "");
    }
  });

  it("prevents duplicate requests while already loading", async () => {
    let called = false;
    const ok = await apiMod.submitPostGeneration({
      bullets: "Valid bullet point",
      tone: "Professional",
      length: "Medium",
      emojiLevel: "Medium",
      isLoading: true,
      postGenerator: async () => {
        called = true;
        return { data: { post: "post" } };
      },
      setIsLoading: () => {},
      setErrorMessage: () => {},
      setGeneratedPost: () => {},
    });
    assert.equal(ok, false);
    assert.equal(called, false);
  });

  it("tracks loading state and stores trimmed post on success", async () => {
    const loadingStates = [];
    let errorMessage = "stale error";
    let generatedPost = "";
    let sentPayload = null;

    const ok = await apiMod.submitPostGeneration({
      bullets: "  Launched new AI reliability checks  ",
      tone: "Technical",
      length: "Short",
      emojiLevel: "Low",
      isLoading: false,
      postGenerator: async (payload) => {
        sentPayload = payload;
        return { data: { post: "Generated LinkedIn post!" } };
      },
      setIsLoading: (val) => loadingStates.push(val),
      setErrorMessage: (msg) => {
        errorMessage = msg;
      },
      setGeneratedPost: (post) => {
        generatedPost = post;
      },
    });

    assert.equal(ok, true);
    assert.deepEqual(loadingStates, [true, false]);
    assert.equal(errorMessage, "");
    assert.equal(generatedPost, "Generated LinkedIn post!");
    assert.equal(sentPayload.bullets, "Launched new AI reliability checks");
  });

  it("handles empty response, API errors, and timeouts cleanly", async () => {
    const failureCases = [
      {
        postGenerator: async () => ({ data: { post: "   " } }),
        expectedMsg: /empty or invalid response/i,
      },
      {
        postGenerator: async () => {
          const err = new Error("timeout");
          err.code = "ECONNABORTED";
          throw err;
        },
        expectedMsg: /timed out/i,
      },
      {
        postGenerator: async () => {
          throw { response: { data: { detail: "AI service rate limit reached. Please wait and try again." } } };
        },
        expectedMsg: /rate limit reached/i,
      },
      {
        postGenerator: async () => {
          throw {
            response: {
              data: { detail: [{ msg: "String should have at least 1 character" }] },
            },
          };
        },
        expectedMsg: /at least 1 character/i,
      },
      {
        postGenerator: async () => {
          throw { isAxiosError: true, message: "Network Error" };
        },
        expectedMsg: /Unable to reach the backend server/i,
      },
    ];

    for (const testCase of failureCases) {
      const loadingStates = [];
      let errorMessage = "";
      let generatedPost = "Existing valid post";

      const originalConsoleError = console.error;
      console.error = () => {};
      let ok;
      try {
        ok = await apiMod.submitPostGeneration({
          bullets: "Valid bullet point",
          tone: "Professional",
          length: "Medium",
          emojiLevel: "Medium",
          isLoading: false,
          postGenerator: testCase.postGenerator,
          setIsLoading: (val) => loadingStates.push(val),
          setErrorMessage: (msg) => {
            errorMessage = msg;
          },
          setGeneratedPost: (post) => {
            generatedPost = post;
          },
        });
      } finally {
        console.error = originalConsoleError;
      }

      assert.equal(ok, false);
      assert.deepEqual(loadingStates, [true, false]);
      assert.match(errorMessage, testCase.expectedMsg);
      assert.equal(generatedPost, "Existing valid post");
    }
  });
});

