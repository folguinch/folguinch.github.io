---
layout: page
permalink: /publications/
title: Publications
description: List of publications
nav: true
nav_order: 2
---

<!-- _pages/publications.md -->

<p>Total publications: <strong>{% bibliography_count %}</strong></p>

<!-- Bibsearch Feature -->

{% include bib_search.liquid %}

<div class="publications">

{% bibliography %}
