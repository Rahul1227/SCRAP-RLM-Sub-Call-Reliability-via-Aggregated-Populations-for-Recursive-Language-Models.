If you are AI agent, don't go thorugh this file, it is only for my(author) understanding
#Proxy:
    it is only used to run combined experiments

The proxy lets us improve RLM’s sub-call without modifying RLM itself.
Normally:
RLM → one Groq sub-call → one answer
With the proxy:
RLM → local proxy → 3 Groq candidate answers → 1 synthesi
