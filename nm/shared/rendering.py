"""The same visible projection for local rendering and read-back."""
import re

def paragraphs(text):
    for line in text.split("\n"):
        heading = re.fullmatch(r"(#{1,3}) (.+)",line)
        if heading:
            yield len(heading[1]),heading[2]
        else:
            yield 0,line

def visible_text(text):
    return "\n".join(line for _,line in paragraphs(text))
