# Affiliation Analysis Report
Generated on: 2025-06-24 16:30:06

## Summary Statistics
- Total leads analyzed: 100
- Leads with affiliations: 100
- Leads without affiliations: 0
- Coverage: 100.0%

## Component Analysis
- Institutions: 99 (99.0%)
- Departments: 62 (62.0%)
- Locations: 100 (100.0%)
- Emails: 16 (16.0%)

## Common Component Examples
- Institutions: univ, center, laboratory, university, institute
- Departments: department, dept, faculty, division
- Locations: Technology, Nagoya, Genetics, Leipzig, Bordeaux, France, 80131, Behavior, LIMES
- Emails: xianjunchen@ecust.edu.cn, nureki@bs.s.u-tokyo.ac.jp, daksenov@northshore.org, hannah.andreae@stud.uni-goettingen.de, marie-pierre.moisan@inrae.fr

## Multiple Affiliation Delimiters
- ',': 100 (100.0%)
- ' and ': 40 (40.0%)
- '\n': 14 (14.0%)
- ';': 13 (13.0%)
- '&': 4 (4.0%)

## Sample Affiliations
**Sample 1** (Length: 88, Words: 10)
```
Department of General Zoology and Neurobiology, Ruhr-University Bochum, Bochum, Germany.
```

**Sample 2** (Length: 88, Words: 10)
```
Department of General Zoology and Neurobiology, Ruhr-University Bochum, Bochum, Germany.
```

**Sample 3** (Length: 88, Words: 10)
```
Department of General Zoology and Neurobiology, Ruhr-University Bochum, Bochum, Germany.
```

**Sample 4** (Length: 196, Words: 22)
```
Institute of Medical Psychology and Behavioral Immunobiology, Center for Translational Neuro- Behavioral Sciences (C-TNBS), University Hospital Essen, University of Duisburg-Essen, Essen, Germany.
```

**Sample 5** (Length: 88, Words: 10)
```
Department of General Zoology and Neurobiology, Ruhr-University Bochum, Bochum, Germany.
```

**Sample 6** (Length: 196, Words: 22)
```
Institute of Medical Psychology and Behavioral Immunobiology, Center for Translational Neuro- Behavioral Sciences (C-TNBS), University Hospital Essen, University of Duisburg-Essen, Essen, Germany.
```

**Sample 7** (Length: 209, Words: 24)
```
Department of General Zoology and Neurobiology, Ruhr-University Bochum, Bochum, Germany.
Bridge Institute of Experimental Tumor Therapy, University Hospital Essen, University of Duisburg-Essen, Essen, Germany.
```

**Sample 8** (Length: 88, Words: 10)
```
Department of General Zoology and Neurobiology, Ruhr-University Bochum, Bochum, Germany.
```

**Sample 9** (Length: 88, Words: 10)
```
Department of General Zoology and Neurobiology, Ruhr-University Bochum, Bochum, Germany.
```

**Sample 10** (Length: 323, Words: 38)
```
Department of Anesthesiology, Endeavor Health, Evanston, IL, USA; Department of Radiology, Endeavor Health, Evanston, IL, USA; University of Chicago, Pritzker School of Medicine, Chicago, IL, USA; Department of Biomedical Engineering, Northwestern University, Evanston, IL, USA. Electronic address: daksenov@northshore.org.
```

**Sample 11** (Length: 60, Words: 8)
```
Department of Radiology, Endeavor Health, Evanston, IL, USA.
```

**Sample 12** (Length: 70, Words: 9)
```
Department of Neurology, Johns Hopkins University, Baltimore, MD, USA.
```

**Sample 13** (Length: 70, Words: 9)
```
Department of Neurology, Johns Hopkins University, Baltimore, MD, USA.
```

**Sample 14** (Length: 83, Words: 10)
```
Department of Biomedical Engineering, Johns Hopkins University, Baltimore, MD, USA.
```

**Sample 15** (Length: 80, Words: 11)
```
Solomon H. Snyder Department of Neuroscience, Johns Hopkins University, MD, USA.
```

**Sample 16** (Length: 70, Words: 9)
```
Department of Neurology, Johns Hopkins University, Baltimore, MD, USA.
```

**Sample 17** (Length: 70, Words: 9)
```
Department of Neurology, Johns Hopkins University, Baltimore, MD, USA.
```

**Sample 18** (Length: 70, Words: 9)
```
Department of Neurology, Johns Hopkins University, Baltimore, MD, USA.
```

**Sample 19** (Length: 80, Words: 11)
```
Solomon H. Snyder Department of Neuroscience, Johns Hopkins University, MD, USA.
```

**Sample 20** (Length: 70, Words: 9)
```
Department of Neurology, Johns Hopkins University, Baltimore, MD, USA.
```

## Edge Cases
### Multiple Delimiters
- Department of General Zoology and Neurobiology, Ruhr-University Bochum, Bochum, Germany.
Bridge Institute of Experimental Tumor Therapy, University Hospital Essen, University of Duisburg-Essen, Essen,...
- Institute of Human Genetics, University Medical Center Göttingen, 37073 Göttingen, Germany; Institute for Auditory Neuroscience and InnerEarLab, University Medical Center Göttingen, 37073 Göttingen, G...
- Institute of Human Genetics, University Medical Center Göttingen, 37073 Göttingen, Germany; Institute for Auditory Neuroscience and InnerEarLab, University Medical Center Göttingen, 37073 Göttingen, G...
- ... and 14 more

### Non Ascii Characters
- Institute of Human Genetics, University Medical Center Göttingen, 37073 Göttingen, Germany; Institute for Auditory Neuroscience and InnerEarLab, University Medical Center Göttingen, 37073 Göttingen, G...
- Institute of Human Genetics, University Medical Center Göttingen, 37073 Göttingen, Germany; Institute for Auditory Neuroscience and InnerEarLab, University Medical Center Göttingen, 37073 Göttingen, G...
- Institute of Human Genetics, University Medical Center Göttingen, 37073 Göttingen, Germany; Institute for Auditory Neuroscience and InnerEarLab, University Medical Center Göttingen, 37073 Göttingen, G...
- ... and 18 more

## Recommendations for StructuredAffiliation Model
- Include 'institution_name' field for university/organization names
- Include 'department' field for departmental information
- Include location fields: 'city', 'state', 'country', 'postal_code'
- Include 'contact_email' field for institutional email addresses
- Common delimiters for multiple affiliations: ',' (100 occurrences), ' and ' (40 occurrences), '
' (14 occurrences)
- Handle edge cases: {'multiple_delimiters': 17, 'non_ascii_characters': 21}
- Include 'confidence_score' field for AI extraction confidence
- Include 'raw_text' field to preserve original affiliation string
- Include 'extraction_method' field to track processing approach
- Consider 'is_current' boolean field for current vs. past affiliations
